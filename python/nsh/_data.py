"""Tabular data, whatever holds it, as columns: what tables and charts read.

`read(data)` takes a pandas or Polars DataFrame (or Series), a NumPy array,
a dict of columns, or a list of dicts, dataclasses, tuples or plain values,
and returns a `Frame` of `Column`s. Nothing is imported or converted up
front: a column knows how to do each job the fast way for what holds it.

- `take(rows)`: the Python values of some rows (a table draws a window);
- `floats()`: the whole column as `bytes` of float64, NaN where a value is
  missing (what the Rust side reads, with no Python object per value);
- `order()`: the rows sorted by it;
- `groups()`: each row's group number, and the groups.

pandas, Polars and NumPy stay optional: data of theirs means the module is
already in `sys.modules`.

Maintainers own this module.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import numbers
import sys
from array import array
from collections.abc import Callable, Iterable, Mapping, Sequence
from decimal import Decimal
from itertools import chain
from operator import attrgetter, itemgetter
from typing import Any, Literal

from nsh._format import MISSING_TYPES, is_missing, plain

Kind = Literal["number", "time", "bool", "text"]
"""What a column holds, which decides its alignment, its axis and its order."""

NAN = float("nan")
EPOCH = dt.datetime(1970, 1, 1)
_NO_VALUE = {"NoneType", *MISSING_TYPES}
SAMPLE = 1000
"""How many values `Column.look` goes by."""


class Column:
    """A column of data. This class works on any sequence of Python values;
    the subclasses replace what their library does faster."""

    def __init__(self, label: Any, values: Sequence[Any] | None = None) -> None:
        self.label = label
        self._values = values
        self._kind: Kind | None = None

    def __len__(self) -> int:
        return len(self.values)

    @property
    def name(self) -> str:
        """Its label as text."""
        return str(self.label)

    @property
    def values(self) -> Sequence[Any]:
        """Every value, as Python objects (kept once made)."""
        if self._values is None:
            self._values = self.take(slice(None))
        return self._values

    @property
    def kind(self) -> Kind:
        """What it holds. Sure, and so it may take reading every value."""
        if self._kind is None:
            self._kind = self._known_kind() or kind_of(self.values)
        return self._kind

    def look(self) -> Kind:
        """What it seems to hold, by values from all over it: enough to lay a
        table out, however long the column."""
        known = self._kind or self._known_kind()
        if known is not None or len(self) <= 2 * SAMPLE:
            return known or self.kind
        return kind_of(self.take(range(0, len(self), len(self) // SAMPLE)))

    def _known_kind(self) -> Kind | None:
        """What it holds, when that can be told without looking."""
        return None

    def take(self, rows: slice | Sequence[int]) -> list[Any]:
        """The values of `rows`: a slice, or row numbers in any order."""
        values = self.values
        if isinstance(rows, slice):
            return list(values[rows])
        return [values[row] for row in rows]

    def floats(self) -> bytes:
        """The values as float64s: numbers, 0 and 1 for bools, seconds since
        1970 for dates. Raises `TypeError` for text."""
        if self.kind == "text":
            if all(is_missing(v) for v in self.values):
                return array("d", [NAN]).tobytes() * len(self.values)
            raise TypeError(f"column {self.name!r} holds text, not numbers")
        if self.kind == "time":
            return array("d", map(seconds, self.values)).tobytes()
        try:
            return array("d", self.values).tobytes()
        except TypeError:  # a None or a pd.NA among them
            return array("d", [NAN if is_missing(v) else v for v in self.values]).tobytes()

    def order(self, descending: bool = False) -> array[int]:
        """The row numbers sorted by value, equal ones in the order they
        were and missing ones last."""
        values = self.values
        missing = [row for row, value in enumerate(values) if is_missing(value)]
        if missing:
            gone = set(missing)
            rows = [row for row in range(len(values)) if row not in gone]
        else:
            rows = list(range(len(values)))
        try:
            rows = sorted(rows, key=values.__getitem__, reverse=descending)
        except Exception:  # values that don't compare (a mixed column, arrays)
            rows = sorted(rows, key=lambda row: str(values[row]), reverse=descending)
        return array("q", rows + missing)

    def text(self) -> Callable[[Any], str]:
        """How its values print when nobody says: dates without the time of
        day when they are all midnight, and `plain` for the rest."""
        if self.look() != "time":
            return plain
        some = [
            v
            for v in self.take(slice(SAMPLE))
            if isinstance(v, dt.datetime) and not is_missing(v)  # pd.NaT is a datetime
        ]
        if all(v.time() == dt.time() for v in some):
            # One that has a time after all still shows it.
            return lambda v: str(v).removesuffix(" 00:00:00")
        unit = "minutes" if all(v.second == v.microsecond == 0 for v in some) else "seconds"
        return lambda v: v.isoformat(" ", unit) if isinstance(v, dt.datetime) else str(v)

    def groups(self) -> tuple[bytes, list[Any]]:
        """`(each row's group number as float64s, the groups' values)`, the
        groups in the order they first appear; NaN for a missing value."""
        values = self.values
        try:
            found = dict.fromkeys(values)
        except TypeError:  # unhashable values: known by their text
            values = [None if is_missing(v) else str(v) for v in values]
            found = dict.fromkeys(values)
        groups = [value for value in found if not is_missing(value)]
        number: dict[Any, float] = {value: NAN for value in found}
        number.update((value, float(i)) for i, value in enumerate(groups))
        return array("d", map(number.__getitem__, values)).tobytes(), groups


class _Derived(Column):
    """A column read out of records on demand: a table of a million of them
    only touches the rows it draws."""

    def __init__(
        self,
        label: Any,
        records: Sequence[Any],
        read: Callable[[Any], Any],
        fast: Callable[[Any], Any],
    ) -> None:
        """`fast` is a `read` made in C, that may raise where `read` finds a
        value missing."""
        super().__init__(label)
        self._records = records
        self._read = read
        self._fast = fast

    def __len__(self) -> int:
        return len(self._records)

    def take(self, rows: slice | Sequence[int]) -> list[Any]:
        if isinstance(rows, slice):
            records = self._records[rows]
        else:
            records = [self._records[row] for row in rows]
        try:
            return list(map(self._fast, records))
        except LookupError:
            return list(map(self._read, records))


class _Numpy(Column):
    """A 1-D NumPy array."""

    def __init__(self, label: Any, values: Any) -> None:
        super().__init__(label)
        self._array = values

    def __len__(self) -> int:
        return len(self._array)

    def _known_kind(self) -> Kind | None:
        return _DTYPE_KINDS.get(self._array.dtype.kind)

    def take(self, rows: slice | Sequence[int]) -> list[Any]:
        taken = self._array[rows]
        if taken.dtype.kind == "M":
            unit, _ = sys.modules["numpy"].datetime_data(taken.dtype)
            if unit in ("ns", "ps", "fs", "as"):  # Python has none so fine: they'd be ints
                taken = taken.astype("datetime64[us]")
        return taken.tolist()

    def floats(self) -> bytes:
        return _numpy_floats(self._array) if self._array.dtype.kind in "iufbM" else super().floats()

    def order(self, descending: bool = False) -> array[int]:
        if self._array.dtype.kind not in "iufbM":
            return super().order(descending)
        np = sys.modules["numpy"]
        missing = np.isnan(self._array) if self._array.dtype.kind in "fM" else None
        there = np.arange(len(self)) if missing is None else np.flatnonzero(~missing)
        values = self._array[there]
        if descending:  # sorted back to front, twice, so equal ones keep their order
            place = len(values) - 1 - np.argsort(values[::-1], kind="stable")[::-1]
        else:
            place = np.argsort(values, kind="stable")
        rows = there[place]
        return _rows(rows if missing is None else np.concatenate([rows, np.flatnonzero(missing)]))


class _Pandas(Column):
    """A pandas Series."""

    def __init__(self, label: Any, series: Any) -> None:
        super().__init__(label)
        self._series = series

    def __len__(self) -> int:
        return len(self._series)

    def _known_kind(self) -> Kind | None:
        dtype = self._series.dtype
        if isinstance(dtype, sys.modules["pandas"].StringDtype):
            return "text"
        if hasattr(dtype, "categories"):
            return kind_of(dtype.categories)
        return _DTYPE_KINDS.get(getattr(dtype, "kind", "O"))

    def take(self, rows: slice | Sequence[int]) -> list[Any]:
        return self._series.iloc[rows].tolist()

    def floats(self) -> bytes:
        kind = getattr(self._series.dtype, "kind", "O")
        if kind == "M":
            series = self._series
            if getattr(series.dt, "tz", None) is not None:
                series = series.dt.tz_localize(None)  # the wall clock
            return _numpy_floats(series.to_numpy(dtype="datetime64[us]"))
        if kind in "iufb":
            return self._series.to_numpy(dtype="float64", na_value=NAN).tobytes()
        return super().floats()

    def order(self, descending: bool = False) -> array[int]:
        try:
            ordered = self._series.reset_index(drop=True).sort_values(
                ascending=not descending, kind="stable", na_position="last"
            )
        except Exception:  # as in Column
            return super().order(descending)
        return _rows(ordered.index.to_numpy())

    def groups(self) -> tuple[bytes, list[Any]]:
        np = sys.modules["numpy"]
        categories = getattr(getattr(self._series, "cat", None), "categories", None)
        if categories is None:
            codes, found = self._series.factorize()
            groups = found.tolist()
        else:  # a categorical says its order: small, medium, large
            codes, groups = self._series.cat.codes.to_numpy(), categories.tolist()
            used = np.unique(codes[codes >= 0])
            place = np.full(len(groups) + 1, -1)
            place[used] = np.arange(len(used))
            codes, groups = place[codes], [groups[i] for i in used]
        numbers_ = codes.astype("float64")
        numbers_[codes < 0] = NAN
        return numbers_.tobytes(), groups


class _Polars(Column):
    """A Polars Series."""

    def __init__(self, label: Any, series: Any) -> None:
        super().__init__(label)
        self._series = series

    def __len__(self) -> int:
        return len(self._series)

    def _known_kind(self) -> Kind:
        pl = sys.modules["polars"]
        dtype = self._series.dtype
        if dtype.is_numeric():
            return "number"
        if dtype == pl.Boolean:
            return "bool"
        return "time" if dtype in (pl.Date, pl.Datetime) else "text"

    def take(self, rows: slice | Sequence[int]) -> list[Any]:
        taken = self._series[rows] if isinstance(rows, slice) else self._series.gather(rows)
        return taken.to_list()

    def _floats(self) -> Any:
        """A Float64 series, null where a value is missing."""
        pl = sys.modules["polars"]
        series = self._series
        if self.kind == "time":
            if getattr(series.dtype, "time_zone", None) is not None:
                series = series.dt.replace_time_zone(None)  # the wall clock
            return series.cast(pl.Datetime("us")).to_physical().cast(pl.Float64) / 1e6
        return series.cast(pl.Float64).fill_nan(None)

    def floats(self) -> bytes:
        if self.kind == "text":
            return super().floats()
        series = self._floats().fill_null(NAN)
        if "numpy" in sys.modules:
            return series.to_numpy().tobytes()
        return array("d", series.to_list()).tobytes()

    def order(self, descending: bool = False) -> array[int]:
        pl = sys.modules["polars"]
        series = self._series
        if series.dtype.is_float():
            series = series.fill_nan(None)
        try:
            rows = pl.DataFrame({"value": series}).with_row_index("row")
            ordered = rows.sort(
                "value", descending=descending, nulls_last=True, maintain_order=True
            ).get_column("row")
        except pl.exceptions.PolarsError:  # a type that has no order
            return super().order(descending)
        return _rows(ordered.to_numpy()) if "numpy" in sys.modules else array("q", ordered)


_DTYPE_KINDS: dict[str, Kind] = {
    "i": "number",
    "u": "number",
    "f": "number",
    "b": "bool",
    "M": "time",
}
"""NumPy's (and pandas') `dtype.kind`; the others need a look at the values."""


def kind_of(values: Iterable[Any]) -> Kind:
    """What `values` are."""
    # The set of their types, not one by one: it is made in C, so a million
    # cost a few milliseconds.
    types = {t for t in set(map(type, values)) if t.__name__ not in _NO_VALUE}
    if not types:
        return "text"
    if all(issubclass(t, bool) or t.__name__ == "bool_" for t in types):
        return "bool"
    if all(issubclass(t, (numbers.Real, Decimal)) and t is not bool for t in types):
        return "number"
    if all(issubclass(t, dt.date) or t.__name__ == "datetime64" for t in types):
        return "time"
    return "text"


def _rows(numbers_: Any) -> array[int]:
    """A NumPy array of row numbers as an `array`."""
    rows = array("q")
    rows.frombytes(numbers_.astype("int64").tobytes())
    return rows


def _numpy_floats(values: Any) -> bytes:
    np = sys.modules["numpy"]
    if values.dtype.kind != "M":
        return values.astype("float64").tobytes()
    out = values.astype("datetime64[us]").astype("int64") / 1e6
    out[np.isnat(values)] = NAN
    return out.tobytes()


class Frame:
    """Columns of the same length. The first `n_index` are the index."""

    __slots__ = ("columns", "n_rows", "n_index", "who")

    def __init__(self, columns: list[Column], n_rows: int, n_index: int, who: str) -> None:
        self.columns = columns
        self.n_rows = n_rows
        self.n_index = n_index
        self.who = who

    def __len__(self) -> int:
        return self.n_rows

    @property
    def labels(self) -> list[Any]:
        return [column.label for column in self.columns]

    @property
    def keys(self) -> list[str]:
        """A name for each column that no other has: `a`, `b`, `a#2`."""
        keys: list[str] = []
        for column in self.columns:
            key, n = column.name, 1
            while key in keys:
                n += 1
                key = f"{column.name}#{n}"
            keys.append(key)
        return keys

    @property
    def numbered(self) -> bool:
        """Whether the index is only numbers with no name: what a filtered
        pandas frame is left with, and says nothing about its rows."""
        index = self.columns[: self.n_index]
        return len(index) == 1 and index[0].name == "" and index[0].look() == "number"

    def without_index(self) -> Frame:
        return Frame(self.columns[self.n_index :], self.n_rows, 0, self.who)

    def column(self, label: Any) -> Column:
        """The column called `label`; `ValueError` names the ones there are."""
        for matches in (lambda c: c.label == label, lambda c: c.name == str(label)):
            for column in self.columns:
                if matches(column):
                    return column
        raise self._unknown(label)

    def check(self, labels: Iterable[Any]) -> None:
        """Raises `ValueError` if one of `labels` is no column's."""
        for label in labels:
            self.column(label)

    def cleared(self) -> Frame:
        """The same columns, with no rows."""
        columns = []
        for column in self.columns:
            bare = Column(column.label, ())
            bare._kind = column.look()  # numbers stay on the right
            columns.append(bare)
        return Frame(columns, 0, self.n_index, self.who)

    def _unknown(self, label: Any) -> ValueError:
        return ValueError(
            f"{self.who}: no column {label!r} (columns: {[c.name for c in self.columns]})"
        )

    def select(self, labels: Sequence[Any]) -> Frame:
        """The columns `labels`, in that order; the index stays first."""
        index, rest = self.columns[: self.n_index], self.columns[self.n_index :]
        by_label: dict[Any, Column] = {}
        for column in rest:
            by_label.setdefault(column.label, column)
        for label in labels:
            if label not in by_label:
                raise self._unknown(label)
        return Frame(
            index + [by_label[label] for label in labels], self.n_rows, self.n_index, self.who
        )


def read(
    data: Any,
    *,
    columns: Sequence[Any] | None = None,
    index: bool | None = None,
    who: str = "nsh",
) -> Frame:
    """`data` as a `Frame`.

    `columns` picks and orders the columns, or names those of data that has
    no names. `index` shows the row labels first: `None` shows a pandas
    index that isn't the default one, `True` any (row numbers from 0 for
    other data). `who` is the function error messages speak for.
    """
    return read_all(data, columns=columns, index=index, who=who)[1]


def read_all(
    data: Any,
    *,
    columns: Sequence[Any] | None = None,
    index: bool | None = None,
    who: str = "nsh",
) -> tuple[Frame, Frame]:
    """`data` with every column it has, and what `read` makes of it."""
    if isinstance(data, (str, bytes)):
        raise TypeError(f"{who} can't show a {type(data).__name__}; give it rows or a DataFrame")
    library = type(data).__module__.partition(".")[0]
    if library in ("pandas", "polars") and hasattr(data, "to_frame"):
        name = data.name  # a Series is a frame of one column
        data = data.to_frame("value" if name is None or name == "" else name)

    named = True  # whether the data itself names its columns
    n_index = 0
    if library == "polars" and hasattr(data, "get_columns"):
        found: list[Column] = [_Polars(s.name, s) for s in data.get_columns()]
        n_rows = len(data)
    elif hasattr(data, "columns") and hasattr(data, "itertuples"):  # pandas
        n_rows = len(data)
        found = [_Pandas(label, data.iloc[:, i]) for i, label in enumerate(data.columns)]
        if index is None:
            index = not _is_default_index(data.index)
        if index:
            pd = sys.modules["pandas"]
            levels = [
                _Pandas("" if name is None else name, pd.Series(data.index.get_level_values(i)))
                for i, name in enumerate(data.index.names)
            ]
            found = [*levels, *found]
            n_index = len(levels)
    else:
        found, n_rows, named = _read_python(data, columns, who)
        if index:
            found = [Column("", range(n_rows)), *found]
            n_index = 1
    frame = Frame(found, n_rows, n_index, who)
    return frame, frame if columns is None or not named else frame.select(columns)


def _column(label: Any, values: Any) -> Column:
    """A column of a dict: an array, a series, or anything to list."""
    library = type(values).__module__.partition(".")[0]
    if library == "numpy" and getattr(values, "ndim", 0) == 1:
        return _Numpy(label, values)
    if library == "pandas" and hasattr(values, "iloc"):
        return _Pandas(label, values)
    if library == "polars" and hasattr(values, "gather"):
        return _Polars(label, values)
    return Column(label, values if isinstance(values, (list, tuple, range)) else list(values))


def _read_python(
    data: Any, columns: Sequence[Any] | None, who: str
) -> tuple[list[Column], int, bool]:
    """`(columns, row count, whether the data named them)` of plain Python
    data and NumPy arrays."""
    if isinstance(data, Mapping):  # a dict of columns
        try:
            found = [_column(label, values) for label, values in data.items()]
        except TypeError:
            raise TypeError(
                f"{who}: a dict must map each column name to a list of values"
            ) from None
        lengths = {len(column) for column in found}
        if len(lengths) > 1:
            raise ValueError(f"{who}: the lists of a dict must have the same length")
        return found, lengths.pop() if lengths else 0, True
    if hasattr(data, "columns") and hasattr(data, "iter_rows"):  # shaped like Polars
        names = list(data.columns)
        rows = list(data.iter_rows())
        return [_nth(name, rows, i) for i, name in enumerate(names)], len(rows), True
    if not isinstance(data, Iterable):
        raise TypeError(f"{who} can't show a {type(data).__name__}")

    if type(data).__module__.partition(".")[0] == "numpy" and data.ndim in (1, 2):
        if data.dtype.names and data.ndim == 1:  # a structured array names its columns
            return [_Numpy(name, data[name]) for name in data.dtype.names], len(data), True
        arrays = [data] if data.ndim == 1 else list(data.T)
        labels = _names(columns, len(arrays), data.ndim == 1, who)
        return (
            [_Numpy(label, values) for label, values in zip(labels, arrays, strict=True)],
            len(data),
            columns is None,
        )

    records = data if isinstance(data, (list, tuple)) else list(data)
    if not records:
        return [Column(label, ()) for label in columns or ()], 0, True
    first = records[0]
    if isinstance(first, Mapping):  # the union of keys, in first-seen order
        keys = dict.fromkeys(chain.from_iterable(records))
        return [_keyed(key, records) for key in keys], len(records), True
    if dataclasses.is_dataclass(first) and not isinstance(first, type):
        names = [f.name for f in dataclasses.fields(first)]
        return [_field(name, records) for name in names], len(records), True
    if isinstance(first, (str, bytes)) or not isinstance(first, Iterable):  # plain values
        (label,) = _names(columns, 1, True, who)
        return [Column(label, records)], len(records), columns is None

    rows = [r if isinstance(r, (list, tuple)) else list(r) for r in records]
    fields = getattr(first, "_fields", None)  # namedtuples name their columns
    width = max(map(len, rows))
    labels = list(fields) if fields is not None else _names(columns, width, False, who)
    named = fields is not None or columns is None
    return [_nth(label, rows, i) for i, label in enumerate(labels)], len(rows), named


def _names(columns: Sequence[Any] | None, width: int, single: bool, who: str) -> list[Any]:
    """The labels of data that has none: `columns`, or numbers from 0."""
    if columns is None:
        return ["value"] if single else list(range(width))
    if len(columns) != width:
        raise ValueError(f"{who}: {len(columns)} column names for rows of {width} values")
    return list(columns)


def _keyed(key: Any, records: Sequence[Any]) -> Column:
    return _Derived(key, records, lambda record: record.get(key), itemgetter(key))


def _field(name: str, records: Sequence[Any]) -> Column:
    return _Derived(name, records, attrgetter(name), attrgetter(name))


def _nth(label: Any, rows: Sequence[Any], at: int) -> Column:
    return _Derived(label, rows, lambda row: row[at] if at < len(row) else None, itemgetter(at))


def _is_default_index(index: Any) -> bool:
    """A `RangeIndex` from 0 by 1: what a fresh DataFrame has."""
    return (
        type(index).__name__ == "RangeIndex"
        and getattr(index, "start", None) == 0
        and getattr(index, "step", None) == 1
    )


def seconds(value: Any) -> float:
    """A date or a datetime as seconds since 1970, by its own clock (a time
    zone doesn't move it): what a time axis places it by."""
    if is_missing(value):
        return NAN
    if isinstance(value, dt.datetime):
        return (value.replace(tzinfo=None) - EPOCH).total_seconds()
    if isinstance(value, dt.date):
        return (value - EPOCH.date()).days * 86400.0
    return value.astype("datetime64[us]").astype("int64") / 1e6  # np.datetime64


def moment(value: float) -> dt.datetime:
    """`seconds` undone."""
    return EPOCH + dt.timedelta(seconds=value)
