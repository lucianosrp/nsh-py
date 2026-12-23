"""Charts with an x axis: lines, areas and bars."""

from __future__ import annotations

import math
from array import array
from collections.abc import Callable, Mapping
from typing import Any, Literal, NamedTuple, get_args

from nsh import _core
from nsh._charts import ticks
from nsh._charts.colors import Colors, Palette, wash
from nsh._charts.frame import PLOT_CLASS, Line, Tip, chart, legend, off, plot_id, tooltip
from nsh._charts.layout import (
    BOTTOM,
    LABEL_GAP,
    TOP,
    along_axis_of,
    names_along,
    shorten,
    value_axis,
    width_of,
)
from nsh._charts.series import NOTHING, Agg, Columns, Series, Table, follow, tabulate
from nsh._data import Frame, moment
from nsh._element import Element, Prop
from nsh._format import Format, formatter, number_formatter, place, show
from nsh._signals import computed, signal
from nsh.primitives.plot import Axes, Axis, Figure, Mark, plot

Curve = Literal["linear", "smooth", "step"]
"""How a line goes from point to point."""

DOT_CLASS = "size-2.5 rounded-full border-2 border-background"
BAR_LABEL_CLASS = "text-xs text-foreground"
"""With its distance from the bar's end: see `_label_gap`."""

DRAWN = 1000
"""A line of more points than four times this is drawn through the first,
the last, the lowest and the highest of this many stretches of it: more
than a screen has columns, so it looks the same."""

BAND_GAP = 0.3
BAR_WIDTH = 40
"""The widest a bar gets, in points."""
LINE = 16
"""The height of a name beside a bar."""


class Drawn(NamedTuple):
    """The table as drawn: without the hidden series, and thinned out."""

    x: array[float]
    series: list[Series]
    columns: list[bytes]
    """`x`, then a column per series."""
    tops: list[bytes]
    """Where each series ends: its values, piled up when stacked."""
    parts: tuple[list[bytes], list[bytes], bytes] | None
    """Bars with losses among them: `_core.up_and_down` of the values."""


def xy_chart(
    kind: Literal["line", "area", "bar"],
    data: Any,
    *,
    who: str,
    x: Any,
    y: Columns,
    by: Any,
    agg: Agg,
    labels: Mapping[Any, str] | None,
    colors: Colors | None,
    format: Format | None,  # noqa: A002
    x_format: Format | None,
    y_range: tuple[float, float] | None,
    show_legend: bool | None,
    on_press: Callable[[Any], Any] | None,
    accessibility_label: Prop[str] | None,
    class_: Prop[str] | None,
    test_id: str | None,
    curve: Curve = "linear",
    stacked: bool = False,
    horizontal: bool = False,
    show_values: bool = False,
) -> Element:
    if curve not in get_args(Curve):
        raise ValueError(f"curve must be one of {get_args(Curve)!r}, not {curve!r}")
    palette = Palette(colors)
    hidden = signal(frozenset())
    hovered = signal(None)
    text_of = number_formatter(format)

    def read(frame: Frame) -> Table:
        return tabulate(frame, x=x, y=y, by=by, agg=agg, labels=labels, palette=palette)

    table = follow(data, read, NOTHING, who=who)

    @computed
    def drawn() -> Drawn:
        whole = table()
        gone = off(hidden(), (s.key for s in whole.series))
        series = [s for s in whole.series if s.key not in gone]
        columns = [whole.x, *(s.values for s in series)]
        if kind != "bar":
            rows = _core.decimate(columns[1:], DRAWN)
            if rows is not None:
                columns = _core.gather(columns, rows)
        tops, parts = columns[1:], None
        if kind == "bar":
            parts = _core.up_and_down(tops)
        if stacked and len(series) > 1:
            tops = _core.stack(tops) if parts is None else [*map(_total, parts[:2])]
        places = array("d")
        places.frombytes(columns[0])
        return Drawn(places, series, columns, tops, parts)

    # Where things go.

    @computed
    def extent() -> tuple[float, float, bool]:
        """The values to make room for, and whether they are all whole."""
        low, high, whole = _core.extent(drawn().tops) or (0.0, 1.0, False)
        if kind != "line":  # their length is the value: they start at 0
            low, high = min(low, 0.0), max(high, 0.0)
            if low == high:
                high = 1.0
        return low, high, whole

    def values(room: float, *, upright: bool) -> Axis:
        return value_axis(extent(), room, format, fixed=y_range, upright=upright)

    def x_axis(room: float) -> Axis:
        if kind == "bar":
            return bands(room)
        if table().kind == "text":
            return name_axis(room)
        across = _core.extent(drawn().columns[:1])
        return Axis() if across is None else along_axis_of(table().kind, across, room, x_format)

    def bands(room: float, *, beside: float | None = None) -> Axis:
        """A band per row of bars, its name under it, or `beside` it: then
        that is how wide the names get."""
        n = len(drawn().x)
        dated = table().kind == "time" and x_format is None
        if beside is None:
            middles = [(row + 0.5) * room / n for row in range(n)]
            found = names_along(row_texts(), middles, room, cut=not dated)
        else:
            rows = range(0, n, math.ceil(LINE * n / room))
            found = [(row, shorten(row_texts()[row], beside)) for row in rows]
        if dated and len(found) < n:  # what sets the ones left apart from each other
            rows = [row for row, _ in found]
            texts = ticks.short_dates([drawn().x[row] for row in rows])
            found = list(zip(rows, texts, strict=True))
        side_by_side = 1 if stacked else max(1, len(drawn().series))
        return Axis("band", None, found, gap=BAND_GAP, max_band=BAR_WIDTH * side_by_side)

    def name_axis(room: float) -> Axis:
        """The names under a line, spread from edge to edge."""
        n = len(table().names)
        if n == 1:  # in the middle
            return Axis("linear", (-1, 1), [(0, x_text(0))])
        # Never more of them to measure than could have a letter each.
        rows = range(0, n, math.ceil(n * LABEL_GAP / room))
        middles = [row * room / (n - 1) for row in rows]
        found = names_along([x_text(row) for row in rows], middles, room)
        return Axis("linear", (0, n - 1), [(rows[i], text) for i, text in found])

    def axes(width: float, height: float) -> Axes:
        if empty():
            return Axes()
        if horizontal:
            beside = min(width_of(row_texts()), width * 0.4)
            left, right = beside + LABEL_GAP, float(LABEL_GAP)
            if show_values:
                right += width_of([text for texts in value_texts() for text in texts])
            flat = values(width - left - right, upright=False)
            return Axes(flat, bands(height - BOTTOM, beside=beside), left, right, 0, BOTTOM)
        top = TOP + 12 if show_values else TOP
        upright = values(height - top - BOTTOM, upright=True)
        left = width_of([text for _, text in upright.ticks]) + LABEL_GAP
        return Axes(x_axis(width - left), upright, left, 0, top, BOTTOM)

    # What is drawn.

    def bars() -> list[Mark]:
        """A mark per series. With losses, two, which stand in one place: its
        gains and its losses, each round at its own end."""
        series, parts = drawn().series, drawn().parts
        ups, downs = (drawn().columns[1:], []) if parts is None else parts[:2]
        texts = value_texts() if show_values else [None] * len(series)

        def bar(i: int, *, down: bool = False) -> Mark:
            return Mark(
                "bar",
                1 + i + down * len(series),
                series[i].color.paint("fill"),
                stack="all" if stacked else None if parts is None else str(i),
                radii=_ends(horizontal, down)
                if not stacked or i == _last(downs if down else ups)
                else SQUARE,
                labels=texts[i],
                dot_class=f"{BAR_LABEL_CLASS} {_label_gap(horizontal, down)}",
            )

        gains = [bar(i) for i in range(len(series))]
        if parts is None:
            return gains
        # A pile's losses start at 0 again, not on top of its gains.
        back = Mark("bar", 1 + 2 * len(series), "fill-transparent", stack="all")
        losses = [bar(i, down=True) for i in range(len(series))]
        return [*gains, back, *losses] if stacked else gains + losses

    def areas() -> list[Mark]:
        series = drawn().series
        if stacked and len(series) > 1:
            return [
                Mark(
                    "area", i + 1, s.color.paint("fill", 40), base=i or None, curve=curve
                )  # from the top of the one before
                for i, s in enumerate(series)
            ]
        return [
            Mark("area", i + 1, fill_class=wash(s.color), curve=curve) for i, s in enumerate(series)
        ]

    def lines() -> list[Mark]:
        return [
            Mark(
                "line",
                i + 1,
                f"stroke-2 {s.color.paint('stroke')}",
                dot_class=f"{DOT_CLASS} {s.color.paint('bg')}",
                curve=curve,
            )
            for i, s in enumerate(drawn().series)
        ]

    def figure() -> Figure:
        now = drawn()
        if kind == "bar":
            if now.parts is None:
                return Figure(now.columns, bars())
            ups, downs, back = now.parts
            return Figure([now.columns[0], *ups, *downs, back], bars())
        return Figure(
            [now.columns[0], *now.tops], areas() + lines() if kind == "area" else lines(), 0
        )

    # What it says.

    def press(row: int) -> None:
        if row < len(drawn().x):  # it may be gone since the pointer came
            on_press(table().value(drawn().x[row]))  # type: ignore[misc]

    def x_text(at: float) -> str:
        whole = table()
        if whole.kind == "text":
            return show(whole.names[int(at)], formatter(x_format, str))
        if whole.kind == "number":
            return number_formatter(x_format, place)(at)
        return dates()(at) if x_format is None else formatter(x_format)(moment(at))

    @computed
    def dates() -> Callable[[float], str]:
        return ticks.long_date(drawn().x)

    @computed
    def row_texts() -> list[str]:
        """What stands along the axis for each row."""
        if table().kind == "time" and x_format is None and drawn().x:
            return ticks.short_dates(drawn().x)
        return [x_text(at) for at in drawn().x]

    @computed
    def value_texts() -> list[list[str]]:
        """The text of every bar."""
        columns = [array("d", b"") for _ in drawn().series]
        for column, values in zip(columns, drawn().columns[1:], strict=True):
            column.frombytes(values)
        return [["" if v != v else text_of(v) for v in column] for column in columns]

    def tip() -> Tip | None:
        row, now = hovered(), drawn()
        if row is None or row >= len(now.x):
            return None
        here = [_at(column, row) for column in now.columns[1:]]
        lines = [
            Line(s.title, show(v, text_of), s.color) for s, v in zip(now.series, here, strict=True)
        ]
        if stacked and len(lines) > 1:
            lines.append(Line("Total", text_of(sum(v for v in here if v == v))))
        return Tip(x_text(now.x[row]), lines)

    def spoken() -> str | None:
        now = tip()
        return None if now is None else now.spoken()

    def about() -> str:
        """What a screen reader calls the chart."""
        whole = table()
        drawn_ = ", ".join(s.title for s in whole.series)
        return f"{kind.capitalize()} chart: {drawn_}" + (
            f" by {whole.x_title}" if whole.x_title else ""
        )

    def empty() -> bool:
        now = drawn()
        return not now.x or _core.extent(now.columns[1:]) is None

    return chart(
        plot(
            figure,
            axes,
            tooltip=tooltip(tip),
            on_hover=hovered.set,
            on_press_row=None if on_press is None else press,
            cross_line_class=None if kind == "bar" else "w-px bg-foreground/20",
            accessibility_label=about if accessibility_label is None else accessibility_label,
            accessibility_value=spoken,
            class_=PLOT_CLASS,
            test_id=plot_id(test_id),
        ),
        legend=legend(
            lambda: [(s.key, s.title, s.color) for s in table().series], hidden, show_legend
        ),
        empty=empty,
        class_=class_,
        test_id=test_id,
    )


SQUARE = (0, 0, 0, 0)


def _ends(horizontal: bool, down: bool) -> tuple[float, float, float, float]:
    """The corners of a bar round at its far end: `down` or back from 0, or
    the other way."""
    if horizontal:
        return (4, 0, 0, 4) if down else (0, 4, 4, 0)
    return (0, 0, 4, 4) if down else (4, 4, 0, 0)


def _label_gap(horizontal: bool, down: bool) -> str:
    """The padding between a bar's end and its text."""
    if horizontal:
        return "pr-1.5" if down else "pl-1.5"
    return "pt-1" if down else "pb-1"


def _last(columns: list[bytes]) -> int:
    """The last of the columns with anything in it: the end of a pile."""
    found = [i for i, column in enumerate(columns) if _core.extent([column])]
    return found[-1] if found else -1


def _total(columns: list[bytes]) -> bytes:
    """The columns added up, row by row."""
    return _core.stack(columns)[-1]


def _at(column: bytes, row: int) -> float:
    return memoryview(column).cast("d")[row]
