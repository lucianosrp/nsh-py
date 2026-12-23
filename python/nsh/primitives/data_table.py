"""`data_table`: any number of rows, scrolled, sorted and selected.
Rust: src/elements/data_table.rs."""

from __future__ import annotations

from array import array
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from nsh import _data
from nsh._element import Child, Element, Prop, merge_class, props
from nsh._format import Format, column_formatter, is_missing, plain, show
from nsh._runtime import report_exception
from nsh._signals import Signal, computed, signal
from nsh.primitives.text import text

KIND = "data_table"

ROOT_CLASS = "min-h-0 rounded-md border border-border overflow-hidden bg-background text-foreground"
"""The table's own classes; the caller's `class_` comes after and wins."""
HEADER_CLASS = "bg-muted border-b border-border"
HEADER_CELL_CLASS = "px-3 text-sm font-medium text-muted-foreground"
ROW_CLASS = "border-b border-border/60"
ROW_ODD_CLASS = "bg-muted/40"
"""Added to every second row when `striped`."""
ROW_HOVER_CLASS = "bg-muted/60"
ROW_SELECTED_CLASS = "bg-primary/10"
CELL_CLASS = "px-3 text-sm"
CELL_PADDING = 24
"""The left and right padding of `CELL_CLASS`, in points."""
INDEX_CLASS = "text-muted-foreground"
"""Added to the cells of the index columns."""
SORT_CLASS = "rounded-sm hover:bg-accent"
SORT_ARROW_CLASS = "stroke-muted-foreground/40 selected:stroke-foreground"
RESIZE_HANDLE_CLASS = "bg-border hover:bg-ring"
MOVE_INDICATOR_CLASS = "bg-ring"
PINNED_EDGE_CLASS = "bg-border"
EMPTY_CLASS = "items-center justify-center"

VISIBLE_ROWS = 10
"""How many rows a table with no height of its own shows at a time."""
WHOLE = 400
"""Up to this many rows are handed over at once; more, a window at a time."""


def data_table(
    data: Any,
    *,
    columns: Sequence[Any] | None = None,
    index: bool | None = None,
    labels: Mapping[Any, str] | None = None,
    format: Format | Mapping[Any, Format] | None = None,  # noqa: A002
    widths: Mapping[Any, float] | None = None,
    cell_class: Mapping[Any, Callable[[Any], str | None]] | None = None,
    pinned: Sequence[Any] = (),
    sortable: bool = True,
    sort_by: Any = None,
    descending: bool = False,
    selectable: bool | None = None,
    selected: Signal[Any] | None = None,
    key: Any = None,
    on_select: Callable[[Any], Any] | None = None,
    on_activate: Callable[[Any], Any] | None = None,
    row_height: float = 32,
    striped: bool = False,
    empty: Child = "No rows",
    accessibility_label: Prop[str] | None = None,
    class_: Prop[str] | None = None,
    test_id: str | None = None,
) -> Element:
    """A table for data of any size: it scrolls, sorts, selects rows and
    resizes columns, and only the rows in view cost anything.

        nsh.data_table(df)

    `data` is a pandas or Polars DataFrame, a list of dicts, dataclasses or
    tuples, a dict of columns or a NumPy array, or a **callable returning
    one** (a signal, a computed): the table then follows it.

    **Size.** It shows ten rows at a time. Give it another height with
    `class_="h-96"`, or `class_="flex-1"` to fill what its parent has left.

    **Columns.** `columns` picks and orders them, `labels` renames them
    (`{"qty": "Quantity"}`), `format` says how values print (a format
    string, a function, or a dict of either by column) and `cell_class`
    gives a value Tailwind classes. Columns fit their content unless
    `widths` gives them points; people can drag their edges and their titles.
    `pinned` ones stay at the left while the rest scroll. `index` shows the
    row labels of a pandas frame first: by default, when they say something
    (they have a name, or aren't just numbers).

    `format` and `cell_class` are not asked about missing values, which show
    as "—".

    **Sorting.** Pressing a title sorts by it: up, then down, then not.
    `sort_by` (and `descending`) is what it starts with. Missing values are
    last either way. Your data is never touched.

    **Selecting.** `selectable=True` lets a press or the arrow keys select
    a row. `selected` is a signal that holds which: its position in `data`,
    however the table is sorted, or `None`:

        row = nsh.signal(None)
        nsh.data_table(df, selected=row)
        nsh.text(lambda: "" if row() is None else df["name"].iloc[row()])

    Positions mean something else once `data` is filtered. Name a column of
    unique values as `key`, and `selected` holds the row's value there.
    `on_select(row)` is called with the same (`None` when nothing is
    selected any more), and `on_activate(row)` on Enter and a double press.

    `row_height` is in points, `striped` shades every second row, and
    `empty` is what shows when there are no rows.
    """
    if selectable is None:
        selectable = any(given is not None for given in (selected, on_select, on_activate))
    table = _Table(
        data,
        columns=columns,
        index=index,
        labels=labels or {},
        format=format,
        widths=widths or {},
        cell_class=cell_class or {},
        pinned=pinned,
        sortable=sortable,
        sorting=None if sort_by is None else (sort_by, descending),
        selected=signal(None) if selected is None else selected,
        key=key,
    )
    if not callable(data):
        table.frame()  # a mistake in the arguments raises here, not on the first draw

    def select(row: int | None) -> None:
        chosen = None if row is None else table.identity(row)
        table.selected.set(chosen)
        if on_select is not None:
            on_select(chosen)

    def activate(row: int) -> None:
        if on_activate is not None:
            on_activate(table.identity(row))

    def root_class() -> str:
        rows = min(len(table.frame()), VISIBLE_ROWS) or 3  # room to say it's empty
        return f"{ROOT_CLASS} h-[{(rows + 1) * row_height + 6:g}px]"

    return Element(
        KIND,
        props(
            columns=table.columns,
            rows=table.rows,
            sort=table.sort,
            on_sort=table.sort_by if sortable else None,
            selection=table.selection if selectable else None,
            on_select=select if selectable else None,
            on_activate=activate if on_activate is not None else None,
            selectable=selectable,
            striped=striped,
            row_height=float(row_height),
            accessibility_label=accessibility_label,
            class_=merge_class(root_class if callable(data) else root_class(), class_),
            test_id=test_id,
            header_class=HEADER_CLASS,
            header_cell_class=HEADER_CELL_CLASS,
            sort_class=SORT_CLASS,
            sort_arrow_class=SORT_ARROW_CLASS,
            resize_handle_class=RESIZE_HANDLE_CLASS,
            move_indicator_class=MOVE_INDICATOR_CLASS,
            row_class=ROW_CLASS,
            row_odd_class=ROW_ODD_CLASS,
            row_hover_class=ROW_HOVER_CLASS,
            row_selected_class=ROW_SELECTED_CLASS,
            cell_class=CELL_CLASS,
            cell_padding=float(CELL_PADDING),
            pinned_edge_class=PINNED_EDGE_CLASS,
            empty_class=EMPTY_CLASS,
        ),
        [text(empty, class_="text-sm text-muted-foreground") if isinstance(empty, str) else empty],
    )


class _Table:
    """The data behind one table, and what the Rust side asks of it. Rows
    come numbered as drawn there, and as in `data` everywhere else."""

    def __init__(
        self,
        data: Any,
        *,
        columns: Sequence[Any] | None,
        index: bool | None,
        labels: Mapping[Any, str],
        format: Any,  # noqa: A002
        widths: Mapping[Any, float],
        cell_class: Mapping[Any, Callable[[Any], str | None]],
        pinned: Sequence[Any],
        sortable: bool,
        sorting: tuple[Any, bool] | None,
        selected: Signal[Any],
        key: Any,
    ) -> None:
        self.labels = labels
        self.widths = widths
        self.pinned = [pinned] if isinstance(pinned, str) else list(pinned)
        self.sortable = sortable
        self.key = key
        self.selected = selected
        self.sorting = signal(sorting)
        named = [*labels, *widths, *cell_class, *self.pinned]
        if isinstance(format, Mapping):
            named += format
        if sorting is not None:
            named.append(sorting[0])

        who = "nsh.data_table"
        cleared = _data.read([], columns=columns, who=who)

        def read(data: Any) -> tuple[_data.Frame, _data.Frame]:
            nonlocal cleared
            whole, shown = _data.read_all(data, columns=columns, index=index, who=who)
            if not whole.columns:  # an empty list doesn't say: the columns there were
                return cleared, cleared
            if key is not None:
                whole.column(key)
            if index is None and shown.numbered:
                shown = shown.without_index()
            shown.check(named)
            cleared = shown.cleared()
            return whole, shown

        @computed
        def frames() -> tuple[_data.Frame, _data.Frame]:
            """The data with every column (`key` may be one that isn't shown),
            and with those that show."""
            if not callable(data):
                return read(data)  # a mistake raises where the table is made
            try:
                return read(data())
            except Exception as mistake:  # one in data that changes empties the table
                report_exception(mistake)
                return cleared, cleared

        everything = computed(lambda: frames()[0])
        frame = computed(lambda: frames()[1])

        @computed
        def order() -> array[int] | None:
            """The rows as sorted; `None` when they are as they come."""
            by = self.sort()
            return None if by is None else frame().columns[by[0]].order(by[1])

        @computed
        def printers() -> list[tuple[Callable[[Any], str], Callable[[Any], str | None] | None]]:
            return [
                (column_formatter(format, c.label, c.text()), _of(cell_class, c))
                for c in frame().columns
            ]

        self.everything, self.frame, self.order, self.printers = everything, frame, order, printers

    # What Rust binds to: these run again when the signals they read change.

    def columns(self) -> list[tuple[str, str, float | None, bool, bool, bool, str]]:
        """`(key, title, width, align right, sortable, pinned, classes)`."""
        frame = self.frame()
        out = []
        for i, (key, column) in enumerate(zip(frame.keys, frame.columns, strict=True)):
            name = column.name
            is_index = i < frame.n_index
            out.append(
                (
                    key,
                    str(_of(self.labels, column) or name),
                    _of(self.widths, column),
                    column.look() == "number",
                    self.sortable,
                    is_index or column.label in self.pinned or name in self.pinned,
                    INDEX_CLASS if is_index else "",
                )
            )
        return out

    def rows(
        self, start: int, stop: int
    ) -> tuple[int, int, list[list[str]], list[tuple[int, int, str]]]:
        """The texts of the rows drawn from `start` to `stop`, or of a few
        more: `(how many there are in all, the first one's number, a list of
        texts per column, (row, column, classes) of cells with their own)`."""
        frame, order = self.frame(), self.order()
        total = len(frame)
        if total <= WHOLE:
            start, stop = 0, total
        elif stop > total:  # scrolled to rows that are gone
            start, stop = max(0, min(start, total - (stop - start))), total
        rows = slice(start, stop) if order is None else order[start:stop].tolist()
        texts, classes = [], []
        for c, (column, (text_of, class_of)) in enumerate(
            zip(frame.columns, self.printers(), strict=True)
        ):
            values = column.take(rows)
            texts.append(_each(values, lambda value, of=text_of: show(value, of), plain))
            if class_of is not None:
                found = _each(
                    values,
                    lambda value, of=class_of: None if is_missing(value) else of(value),
                    lambda value: None,
                )
                classes += [(r, c, class_) for r, class_ in enumerate(found) if class_]
        return total, start, texts, classes

    def sort(self) -> tuple[int, bool] | None:
        """The column sorted by and whether it goes down."""
        by = self.sorting()
        if by is None:
            return None
        frame = self.frame()
        if by[0] in frame.keys:
            return frame.keys.index(by[0]), by[1]
        try:
            return frame.columns.index(frame.column(by[0])), by[1]
        except ValueError:  # gone, now that the data changed
            return None

    def selection(self) -> int | None:
        """Where the selected row is drawn."""
        chosen = self.selected()
        if chosen is None:
            return None
        order = self.order()
        try:
            if self.key is not None:
                chosen = self.everything().column(self.key).values.index(chosen)
            elif not 0 <= chosen < len(self.frame()):
                return None
            return chosen if order is None else order.index(chosen)
        except ValueError:  # filtered out
            return None

    # What people do.

    def sort_by(self, column: int | None, descending: bool | None = None) -> None:
        """Sort by a column; with no direction, by the one that comes next."""
        now = self.sort()
        if descending is None and column is not None:
            if now is not None and now[0] == column:  # up, then down, then not
                column, descending = (None if now[1] else column), True
        # By its key: two columns may have the same label.
        by = None if column is None else (self.frame().keys[column], bool(descending))
        self.sorting.set(by)

    def identity(self, row: int) -> Any:
        """What stands for the row drawn at `row`: its position in the data,
        or its `key`."""
        order = self.order.peek()
        position = row if order is None else order[row]
        if self.key is None:
            return position
        return self.everything.peek().column(self.key).take([position])[0]


def _each(
    values: Sequence[Any], f: Callable[[Any], Any], instead: Callable[[Any], Any]
) -> list[Any]:
    """`f` of every value; where it raises, `instead`. A value that a format
    didn't expect costs its own cell, not the table."""
    try:
        return list(map(f, values))
    except Exception as mistake:
        report_exception(mistake)

    def careful(value: Any) -> Any:
        try:
            return f(value)
        except Exception:
            return instead(value)

    return list(map(careful, values))


def _of(by_column: Mapping[Any, Any], column: _data.Column) -> Any:
    """What a dict by column says about `column`, by its label or its name."""
    return by_column.get(column.label, by_column.get(column.name))
