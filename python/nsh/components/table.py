"""`table`: tabular data (a pandas or polars DataFrame, records, columns) as a grid.

Python only: rows of `view` and `text`, styled with theme tokens. It draws
every row it is given, so it suits a few dozen rows inside a page. For
more, or to sort, select and scroll them, use `nsh.data_table`.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any

from nsh import _data
from nsh._element import Child, Element, Prop, merge_class
from nsh._format import NA_TEXT, Format, column_formatter, is_missing, is_number, show
from nsh.primitives import text, view

__all__ = ["NA_TEXT", "table"]

ROOT_CLASS = "flex-col rounded-md border border-border overflow-hidden"
"""The table's own classes; the caller's `class_` comes after and wins."""

HEADER_ROW_CLASS = "flex-row border-b border-border bg-muted"
ROW_CLASS = "flex-row"
STRIPE_CLASS = "bg-muted/50"
"""Added to every second body row when `striped`."""
SEPARATOR_CLASS = "border-t border-border"
"""Added to body rows after the first when not `striped`."""

CELL_CLASS = "px-3 py-2 text-sm text-foreground truncate"
NUMBER_CLASS = "text-right"
"""Added to the cells (and header) of a column holding only numbers."""
INDEX_CLASS = "text-muted-foreground"
"""Added to the cells of the index columns."""
HEADER_CELL_CLASS = "px-3 py-2 text-sm font-medium text-muted-foreground truncate"
FOOTER_CLASS = "px-3 py-2 text-sm text-muted-foreground border-t border-border"
EMPTY_CLASS = "px-3 py-2 text-sm text-muted-foreground"

DEFAULT_WIDTH = "flex-1 min-w-16"
"""A cell's width class unless `widths` names its column: equal shares,
never narrower than a short word. Cells keep to one line and end in "…"
when the text doesn't fit (`truncate`)."""
INDEX_WIDTH = "w-16"
"""The default width of an index column (row numbers are short)."""

EMPTY_TEXT = "No rows"


def table(
    data: Any,
    *,
    columns: Sequence[Any] | None = None,
    index: bool | None = None,
    header: bool = True,
    striped: bool = True,
    max_rows: int | None = None,
    format: Format | Mapping[Any, Format] | None = None,  # noqa: A002
    widths: Mapping[Any, str] | None = None,
    cell_class: Mapping[Any, Callable[[Any], str]] | None = None,
    class_: Prop[str] | None = None,
    test_id: str | None = None,
) -> Element:
    """A table of `data`: a header row, then one row per record.

    `data` can be:

    - a pandas or polars DataFrame (detected by its methods; neither is imported),
    - a list of dicts (records), dataclasses or namedtuples,
    - a dict of lists (one list per column),
    - a list of lists or tuples (a 2-D array works too): name the columns with `columns=`,
    - or a **callable returning any of these**, such as a signal: the table
      is made again when the signals it reads change, so
      `nsh.table(df)` with `df = nsh.signal(frame)` follows `df.set(new_frame)`.

    Arguments:

    - `columns`: which columns to show, in this order (default all). For a
      list of plain lists it names the columns instead.
    - `index`: show the index as leading columns. The default shows a
      pandas index only when it isn't a default `RangeIndex`. For other data,
      `index=True` shows row numbers from 0.
    - `header`: show the header row. `striped`: shade every second row.
    - `max_rows`: draw the first N rows, then a "… N more rows" footer.
      Every row shown is a handful of elements: for thousands of rows use
      `nsh.data_table`, which only makes the ones in view.
    - `format`: how cells print. A function from a value to a string, a
      format string (`"{:,.0f}"`), or a dict from column to either
      (`{"price": "${:,.2f}", "when": lambda d: d.strftime("%b %d")}`).
      Missing values (`None`, NaN, `pd.NA`) always show as "—" and aren't
      passed to it. The default prints ints as they are and floats with two
      decimals (`{:.2f}`, or three significant digits when closer to 0).
    - `widths`: a Tailwind width class per column (`{"name": "w-48"}`);
      the others share the remaining width equally (`flex-1`), except
      index columns, which are `w-16`.
    - `cell_class`: a function per column returning classes for each value
      (`{"status": lambda v: "text-emerald-600" if v == "Paid" else "text-rose-600"}`).
    - `class_`: Tailwind classes added after the default look, so they win.
    - `test_id`: on the root; rows get `f"{test_id}-row-{i}"`, the header
      `f"{test_id}-header"` and the footer `f"{test_id}-more"`.

    Numbers are right-aligned (a column is numeric when all its values are).

        import pandas as pd

        df = pd.DataFrame({"city": ["Oslo", "Rome"], "temp": [4.5, 18.25]})
        nsh.table(df, format={"temp": "{:.1f}°"}, max_rows=100)
    """
    root_class = merge_class(ROOT_CLASS, class_)
    opts = _Options(columns, index, header, striped, max_rows, format, widths, cell_class, test_id)

    if callable(data):
        # A region: made again when the signals `data()` reads change.
        return view(lambda: _parts(data(), opts), class_=root_class, test_id=test_id)
    return view(*_parts(data, opts), class_=root_class, test_id=test_id)


class _Options:
    """What `table` was called with, handed to the render function."""

    __slots__ = (
        "columns",
        "index",
        "header",
        "striped",
        "max_rows",
        "format",
        "widths",
        "cell_class",
        "test_id",
    )

    def __init__(self, *values: Any) -> None:
        for name, value in zip(self.__slots__, values, strict=False):
            setattr(self, name, value)

    def row_id(self, i: int) -> str | None:
        return None if self.test_id is None else f"{self.test_id}-row-{i}"

    def part_id(self, part: str) -> str | None:
        return None if self.test_id is None else f"{self.test_id}-{part}"


def _parts(data: Any, o: _Options) -> list[Child]:
    """The root's children: header, body rows and a footer."""
    frame = _data.read(data, columns=o.columns, index=o.index, who="nsh.table")
    labels, total, n_index = frame.labels, len(frame), frame.n_index
    shown = slice(None if o.max_rows is None else max(o.max_rows, 0))
    rows = (
        list(zip(*(column.take(shown) for column in frame.columns), strict=True))
        if frame.columns
        else [()] * len(range(total)[shown])  # rows of nothing are still rows
    )
    names = [str(label) for label in labels]
    numeric = (
        [_is_numeric_column(col) for col in zip(*rows, strict=False)]
        if rows
        else [False] * len(labels)
    )
    formats = [column_formatter(o.format, label) for label in labels]
    given = o.widths or {}
    cell_classes = o.cell_class or {}
    if len(labels) > n_index:  # records that haven't come yet name no columns
        frame.check((*given, *cell_classes))
    widths = [
        given.get(label, given.get(name, INDEX_WIDTH if c < n_index else DEFAULT_WIDTH))
        for c, (label, name) in enumerate(zip(labels, names, strict=True))
    ]

    def cell_class(base: str, c: int, index_class: str = "") -> str:
        parts = [base, widths[c]]
        if c < n_index and index_class:
            parts.append(index_class)
        if numeric[c]:
            parts.append(NUMBER_CLASS)
        return " ".join(parts)

    def value_class(c: int, value: Any) -> str:
        formatter = cell_classes.get(labels[c], cell_classes.get(names[c]))
        return "" if formatter is None else formatter(value)

    out: list[Child] = []
    if o.header and labels:
        out.append(
            view(
                *(
                    text(name, class_=cell_class(HEADER_CELL_CLASS, c))
                    for c, name in enumerate(names)
                ),
                class_=HEADER_ROW_CLASS,
                test_id=o.part_id("header"),
            )
        )
    for i, row in enumerate(rows):
        row_class = ROW_CLASS
        if o.striped and i % 2 == 1:
            row_class += f" {STRIPE_CLASS}"
        elif not o.striped and i > 0:
            row_class += f" {SEPARATOR_CLASS}"
        out.append(
            view(
                *(
                    text(
                        show(value, formats[c]),
                        class_=" ".join(
                            part
                            for part in (
                                cell_class(CELL_CLASS, c, INDEX_CLASS),
                                value_class(c, value),
                            )
                            if part
                        ),
                    )
                    for c, value in enumerate(row)
                ),
                class_=row_class,
                test_id=o.row_id(i),
            )
        )
    if total == 0:
        out.append(text(EMPTY_TEXT, class_=EMPTY_CLASS))
    elif total > len(rows):
        more = total - len(rows)
        out.append(
            text(
                f"… {more:,} more {'row' if more == 1 else 'rows'}",
                class_=FOOTER_CLASS,
                test_id=o.part_id("more"),
            )
        )
    return out


def _is_numeric_column(values: Iterable[Any]) -> bool:
    present = [v for v in values if not is_missing(v)]
    return bool(present) and all(is_number(v) for v in present)
