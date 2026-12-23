"""`scatter_chart`: how two measures go together, a dot per row."""

from __future__ import annotations

from array import array
from collections.abc import Callable, Mapping, Sequence
from typing import Any, NamedTuple

from nsh import _core
from nsh._charts import frame, layout, ticks
from nsh._charts.colors import Color, Colors, Palette
from nsh._charts.series import follow, numeric, split, title_of
from nsh._data import NAN, Column, Frame, moment
from nsh._element import Element, Prop
from nsh._format import Format, formatter, grouped, number_formatter, place, show
from nsh._signals import computed, signal
from nsh.primitives import text
from nsh.primitives.plot import Axes, Figure, Mark, plot

DRAWN = 5000
"""More dots than this are thinned to one per spot: a cloud of them looks the
same, and the ones that stand alone all stay."""
DOT_CLASS = "rounded-full border-2 border-foreground"
AXIS_TITLE_CLASS = "text-xs text-muted-foreground"


class _Group(NamedTuple):
    key: Any
    title: str
    color: Color


class _Dots(NamedTuple):
    """The dots of the groups that show."""

    x: Column
    y: Column
    size: Column | None
    name: Column | None
    rows: Sequence[int]
    """The row in the data of each dot."""
    places: list[bytes]
    """Where each dot is: x and y."""
    sizes: bytes | None
    group: array[float]
    """The number of the group of each dot."""
    groups: list[_Group]


NOTHING = _Dots(Column(""), Column(""), None, None, (), [b"", b""], None, array("d"), [])


def scatter_chart(
    data: Any,
    *,
    x: Any = None,
    y: Any = None,
    by: Any = None,
    size: Any = None,
    name: Any = None,
    labels: Mapping[Any, str] | None = None,
    colors: Colors | None = None,
    format: Format | None = None,  # noqa: A002
    x_format: Format | None = None,
    x_range: tuple[float, float] | None = None,
    y_range: tuple[float, float] | None = None,
    legend: bool | None = None,
    on_press: Callable[[int], Any] | None = None,
    accessibility_label: Prop[str] | None = None,
    class_: Prop[str] | None = None,
    test_id: str | None = None,
) -> Element:
    """A dot per row of `data`, at its `x` and `y`.

        nsh.scatter_chart(df, x="price", y="units")
        nsh.scatter_chart(df, x="gdp", y="life", size="people", by="continent", name="country")

    `x` and `y` are columns of numbers (or dates, along x). The default is
    the first two. `by` colours the dots by the values of a column, `size`
    makes them as big as a column's numbers, and `name` is the column that
    says what a dot is, on top of its tooltip. Rows with no x, no y or no
    value to colour `by` have no dot.

    `on_press(row)` is called with the position in `data` of the dot
    pressed: the same number `nsh.data_table` selects by. `x_range` and
    `y_range` fix the axes. The rest is as in `nsh.line_chart`.
    """
    palette = Palette(colors)
    hidden = signal(frozenset())
    hovered = signal(None)
    text_of = number_formatter(format)

    def read(table: Frame) -> _Dots:
        across, up = _measures(table, x, y)
        codes, keys = (array("d", bytes(8 * len(table))).tobytes(), [None])
        if by is not None:
            codes, keys = split(table, by)
        groups = [
            _Group(key, title_of(key, labels), color)
            for key, color in zip(keys, palette.colors(keys), strict=True)
        ]
        bigness = None if size is None else numeric(table, size)
        columns = [across.floats(), up.floats(), codes]
        if bigness is not None:
            columns.append(bigness.floats())
        kept = _core.thin(*columns[:3], DRAWN)
        rows: Sequence[int] = range(len(table))
        if kept is not None:
            columns, rows = _core.gather(columns, kept), memoryview(kept).cast("I")
        group = array("d")
        group.frombytes(columns[2])
        return _Dots(
            across,
            up,
            bigness,
            None if name is None else table.column(name),
            rows,
            columns[:2],
            columns[3] if bigness is not None else None,
            group,
            groups,
        )

    dots = follow(data, read, NOTHING, who="nsh.scatter_chart")

    @computed
    def shown() -> list[tuple[_Group, bytes]]:
        """The groups to draw, each with the y of its own dots."""
        now, up = dots(), array("d")
        up.frombytes(now.places[1])
        gone = frame.off(hidden(), (group.key for group in now.groups))
        if len(now.groups) == 1:
            return [(now.groups[0], now.places[1])]
        return [
            (
                group,
                array(
                    "d", [v if g == i else NAN for v, g in zip(up, now.group, strict=True)]
                ).tobytes(),
            )
            for i, group in enumerate(now.groups)
            if group.key not in gone
        ]

    def figure() -> Figure:
        now, groups = dots(), shown()
        columns = [now.places[0], *(up for _, up in groups)]
        if now.sizes is not None:
            columns.append(now.sizes)
        marks = [
            Mark(
                "dot",
                i + 1,
                f"{group.color.paint('fill', 75)} stroke-background stroke-1",
                size=None if now.sizes is None else len(columns) - 1,
                dot_class=DOT_CLASS,
            )
            for i, (group, _) in enumerate(groups)
        ]
        return Figure(columns, marks, x=0)

    def axes(width: float, height: float) -> Axes:
        now = dots()
        flat, up = _core.extent(now.places[:1]), _core.extent([ys for _, ys in shown()])
        if flat is None or up is None:
            return Axes()
        upright = layout.value_axis(up, height - layout.TOP - layout.BOTTOM, format, fixed=y_range)
        left = layout.width_of([text for _, text in upright.ticks]) + layout.LABEL_GAP
        room = width - left - layout.LABEL_GAP
        if now.x.kind == "time":
            along = layout.along_axis_of("time", (*(x_range or flat[:2]), False), room, x_format)
        else:
            along = layout.value_axis(
                flat, room, x_format, fixed=x_range, upright=False, places=True
            )
        return Axes(
            along._replace(grid=True), upright, left, layout.LABEL_GAP, layout.TOP, layout.BOTTOM
        )

    def x_text(value: float) -> str:
        if dots().x.kind == "time":
            return x_dates()(value) if x_format is None else formatter(x_format)(moment(value))
        return number_formatter(x_format, place)(value)

    @computed
    def x_dates() -> Callable[[float], str]:
        return ticks.long_date(memoryview(dots().places[0]).cast("d"))

    def tip() -> frame.Tip | None:
        dot, now = hovered(), dots()
        if dot is None or dot >= len(now.rows):
            return None
        at_x, at_y = (memoryview(place).cast("d")[dot] for place in now.places)
        lines = [
            frame.Line(title_of(now.x.label, labels), x_text(at_x)),
            frame.Line(title_of(now.y.label, labels), show(at_y, text_of)),
        ]
        if now.size is not None:
            value = now.size.take([now.rows[dot]])[0]
            lines.append(frame.Line(title_of(now.size.label, labels), show(value, grouped)))
        group = None if by is None else now.groups[int(now.group[dot])]
        if group is not None and now.name is not None:
            lines.insert(0, frame.Line(title_of(by, labels), group.title, group.color))
        title = "" if group is None else group.title
        if now.name is not None:
            title = show(now.name.take([now.rows[dot]])[0], str)
        return frame.Tip(title, lines)

    def spoken() -> str | None:
        now = tip()
        return None if now is None else now.spoken()

    def press(dot: int) -> None:
        if dot < len(dots().rows):  # it may be gone since the pointer came
            on_press(dots().rows[dot])  # type: ignore[misc]

    def titles() -> tuple[str, str]:
        return title_of(dots().x.label, labels), title_of(dots().y.label, labels)

    return frame.chart(
        plot(
            figure,
            axes,
            tooltip=frame.tooltip(tip),
            on_hover=hovered.set,
            on_press_row=None if on_press is None else press,
            cross_line_class=None,
            accessibility_label=accessibility_label
            or (lambda: "Scatter chart: {1} by {0}".format(*titles())),
            accessibility_value=spoken,
            class_=frame.PLOT_CLASS,
            test_id=frame.plot_id(test_id),
        ),
        legend=frame.legend(
            lambda: [] if by is None else dots().groups,
            hidden,
            legend,
        ),
        above=text(lambda: titles()[1], class_=AXIS_TITLE_CLASS),
        below=text(lambda: titles()[0], class_=f"{AXIS_TITLE_CLASS} text-right"),
        empty=lambda: _core.extent(dots().places[1:]) is None,
        class_=class_,
        test_id=test_id,
    )


def _measures(table: Any, x: Any, y: Any) -> tuple[Column, Column]:
    """The columns for x and y: those named, else the first ones that can be."""
    if x is None or y is None:
        named = [table.column(label) for label in (x, y) if label is not None]
        measures = table.columns[table.n_index :]
        free = iter([c for c in measures if c.kind == "number" and c not in named])
        try:
            x = next(free).label if x is None else x
            y = next(free).label if y is None else y
        except StopIteration:
            raise ValueError(
                f"{table.who} needs two columns of numbers (columns: "
                f"{[c.name for c in table.columns]})"
            ) from None
    return numeric(table, x), numeric(table, y)
