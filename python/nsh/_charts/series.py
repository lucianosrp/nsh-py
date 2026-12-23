"""From any data to what a chart draws: one place per x, and one column of
numbers per series."""

from __future__ import annotations

from array import array
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Literal, NamedTuple, TypeVar

from nsh import _core, _data
from nsh._charts.colors import PALETTE, Color, Palette
from nsh._data import Column, Frame
from nsh._format import is_missing, is_number
from nsh._runtime import report_exception
from nsh._signals import Computed, computed

T = TypeVar("T")

Agg = Literal["sum", "mean", "min", "max", "count"]
"""How rows at the same x become one."""

Columns = Any
"""A column's name, or a list of them."""


class Series(NamedTuple):
    """One line, one colour of bars."""

    key: Any
    """The column or the value of `by` it stands for."""
    title: str
    color: Color
    values: bytes


class Table(NamedTuple):
    """What an xy chart draws."""

    kind: Literal["number", "time", "text"]
    """What is along x."""
    x: bytes
    """Where each row goes: its value, or its number when x is text."""
    names: Sequence[Any]
    """The values along x when they are text."""
    across: Column | None
    """The column along x; `None` stands for the row numbers."""
    x_title: str
    series: list[Series]

    def value(self, at: float) -> Any:
        """What the data itself has where x is `at`: a date with its time
        zone, a whole number as an int."""
        if self.kind == "text":
            return self.names[int(at)]
        if self.across is None:
            return int(at)
        places = array("d")
        places.frombytes(self.across.floats())
        return self.across.take([places.index(at)])[0]


NOTHING = Table("number", b"", (), None, "", [])


def follow(data: Any, read: Callable[[Frame], T], nothing: T, *, who: str) -> Computed[T]:
    """What `read` makes of `data`, again whenever `data` is a callable and
    what it reads changes; `nothing` when there are no rows.

    A mistake in data that stays raises here, where the chart is made. One in
    data that changes is logged, and the chart is empty until it's right.
    """

    @computed
    def found() -> T:
        if not callable(data):
            frame = frame_of(data, who)
            return read(frame) if len(frame) else nothing
        try:
            frame = frame_of(data(), who)
            return read(frame) if len(frame) else nothing
        except Exception as mistake:
            report_exception(mistake)
            return nothing

    if not callable(data):
        found()
    return found


def frame_of(data: Any, who: str) -> Frame:
    """`data` as columns. A dict from name to number is two of them."""
    if isinstance(data, Mapping) and data and all(map(_is_one, data.values())):
        data = {"name": list(data), "value": list(data.values())}
    return _data.read(data, who=who)


def _is_one(value: Any) -> bool:
    """Whether `value` is one number, or a missing one: no list of them."""
    return is_number(value) or is_missing(value)


def along(frame: Frame, x: Any) -> Column | None:
    """The column to go along: `x`, else an index that says something, else
    the first column that isn't numbers, else any index. `None` stands for
    the row numbers."""
    if x is not None:
        return frame.column(x)
    index, columns = frame.columns[: frame.n_index], frame.columns[frame.n_index :]
    if index and not frame.numbered:
        return index[0]
    return next((c for c in columns if c.kind != "number"), index[0] if index else None)


def measured(frame: Frame, y: Columns, but: Sequence[Column | None]) -> list[Column]:
    """The columns to draw: those `y` names, else every one of numbers."""
    if y is None:
        found = [c for c in frame.columns[frame.n_index :] if c.kind == "number" and c not in but]
        if not found:
            raise ValueError(f"{frame.who}: there is no column of numbers to draw; name one as y")
        return found
    if isinstance(y, (list, tuple)):
        return [numeric(frame, label) for label in y]
    return [numeric(frame, y)]


def numeric(frame: Frame, label: Any) -> Column:
    column = frame.column(label)
    if column.kind == "text" and len(column) and column.groups()[1]:
        raise ValueError(f"{frame.who}: column {column.name!r} holds text, not numbers")
    return column


def split(frame: Frame, by: Any) -> tuple[bytes, list[Any]]:
    """The groups of column `by`: each row's number, and their values."""
    codes, groups = frame.column(by).groups()
    if len(groups) > len(PALETTE):
        raise ValueError(
            f"{frame.who}: by={by!r} makes {len(groups)} series, and more than "
            f"{len(PALETTE)} can't be told apart. Keep the ones that matter, or put the "
            f"rest together as one."
        )
    return codes, groups


def title_of(key: Any, labels: Mapping[Any, str] | None) -> str:
    labels = labels or {}
    return str(labels.get(key, labels.get(str(key), key)))


def tabulate(
    frame: Frame,
    *,
    x: Any,
    y: Columns,
    by: Any,
    agg: Agg,
    labels: Mapping[Any, str] | None,
    palette: Palette,
) -> Table:
    """The table a line, area or bar chart draws: a row per distinct x, up
    from the smallest, or as they come when they are text."""
    across = along(frame, x)
    group = None if by is None else frame.column(by)

    if agg == "count" and y is None:
        ones = Column("count", range(1, len(frame) + 1))
        columns = [ones]
    else:
        columns = measured(frame, y, (across, group))
    if group is not None and len(columns) != 1:
        raise ValueError(
            f"{frame.who}: by={by!r} splits one column into series; name it as y "
            f"(there are {[c.name for c in columns]})"
        )

    names: Sequence[Any] = ()
    if across is None:
        kind, places = "number", array("d", range(len(frame))).tobytes()
    elif across.kind in ("number", "time"):
        kind, places = across.kind, across.floats()
    else:
        kind = "text"
        places, names = across.groups()

    values = [c.floats() for c in columns]
    if group is not None:
        codes, keys = split(frame, by)
        places, values = _core.pivot(places, values, agg, codes, len(keys))
    else:
        keys = [c.label for c in columns]
        if across is not None:  # row numbers are distinct as they are
            places, values = _core.pivot(places, values, agg)

    shown = [
        Series(key, title_of(key, labels), color, column)
        for key, color, column in zip(keys, palette.colors(keys), values, strict=True)
    ]
    x_title = "" if across is None else title_of(across.label, labels)
    return Table(kind, places, names, across, x_title, shown)  # type: ignore[arg-type]
