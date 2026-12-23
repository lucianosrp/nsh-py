"""`pie_chart`: the parts of a whole, as a pie or a donut."""

from __future__ import annotations

from array import array
from collections.abc import Callable, Mapping
from typing import Any, NamedTuple

from nsh import _core
from nsh._charts import frame
from nsh._charts.colors import MUTED, PALETTE, Color, Colors, Palette
from nsh._charts.series import along, follow, measured, title_of
from nsh._data import Frame
from nsh._element import Child, Element, Prop
from nsh._format import Format, number_formatter, show
from nsh._signals import computed, signal
from nsh.primitives import text, view
from nsh.primitives.plot import Axes, Figure, Mark, plot

HOLE = 0.62
"""How much of a donut's radius is hole."""
CENTER_CLASS = "absolute inset-0 items-center justify-center pointer-events-none"

OTHER = object()
"""The key of the slices put together."""


class _Slice(NamedTuple):
    key: Any
    title: str
    color: Color
    value: float


def pie_chart(
    data: Any,
    *,
    names: Any = None,
    values: Any = None,
    donut: bool = False,
    center: Child = None,
    labels: Mapping[Any, str] | None = None,
    colors: Colors | None = None,
    format: Format | None = None,  # noqa: A002
    legend: bool | None = None,
    on_press: Callable[[Any], Any] | None = None,
    accessibility_label: Prop[str] | None = None,
    class_: Prop[str] | None = None,
    test_id: str | None = None,
) -> Element:
    """A slice for each name, as big as its share of the total.

        nsh.pie_chart({"Rent": 1200, "Food": 450, "Fun": 200})
        nsh.pie_chart(df, names="product", values="revenue", donut=True)

    `names` is the column that names the slices and `values` the one that
    sizes them. The default is the first column that isn't numbers, and the
    first that is. Rows of the same name add up. Past eight slices the
    smallest go together as "Other"; a `nsh.bar_chart` compares many
    things better.

    A `donut` has a hole with the total in it, or `center`: a string, an
    element or a callable. The tooltip has each slice's share, and pressing
    a name in the legend leaves its slice out. `on_press(name)` is called
    with the name of the slice pressed (`None` for "Other"). The rest is as
    in `nsh.line_chart`.
    """
    palette = Palette(colors)
    hidden = signal(frozenset())
    hovered = signal(None)
    text_of = number_formatter(format)

    def read(table: Frame) -> list[_Slice]:
        named = along(table, names)
        size = measured(table, values, (named,))[0]
        if named is None:
            places, keys = array("d", range(len(table))).tobytes(), list(range(len(table)))
        else:
            places, keys = named.groups()
        _, (sums,) = _core.pivot(places, [size.floats()], "sum")
        found = [
            (key, value)
            for key, value in zip(keys, memoryview(sums).cast("d"), strict=True)
            if value > 0
        ]
        most = len(PALETTE)
        rest = []
        if len(found) > most:
            ranked = sorted(found, key=lambda pair: pair[1], reverse=True)
            kept = {key for key, _ in ranked[: most - 1]}
            rest = [value for key, value in found if key not in kept]
            found = [pair for pair in found if pair[0] in kept]
        shown = [
            _Slice(key, title_of(key, labels), color, value)
            for (key, value), color in zip(
                found, palette.colors(key for key, _ in found), strict=True
            )
        ]
        return shown + ([_Slice(OTHER, "Other", MUTED, sum(rest))] if rest else [])

    slices = follow(data, read, [], who="nsh.pie_chart")

    @computed
    def drawn() -> list[_Slice]:
        gone = frame.off(hidden(), (s.key for s in slices()))
        return [s for s in slices() if s.key not in gone]

    @computed
    def total() -> float:
        return sum(s.value for s in drawn())

    def figure() -> Figure:
        now = drawn()
        return Figure(
            [array("d", [s.value for s in now]).tobytes()],
            [
                Mark(
                    "pie",
                    0,
                    "stroke-background stroke-2",
                    row_classes=[s.color.paint("fill") for s in now],
                    inner_radius=HOLE if donut else 0,
                )
            ],
        )

    def tip() -> frame.Tip | None:
        at, now = hovered(), drawn()
        if at is None or at >= len(now):
            return None
        here = now[at]
        lines = [
            frame.Line("Value", show(here.value, text_of), here.color),
            frame.Line("Share", f"{here.value / total():.1%}"),
        ]
        return frame.Tip(here.title, lines)

    def spoken() -> str | None:
        now = tip()
        return None if now is None else now.spoken()

    def press(at: int) -> None:
        if at < len(drawn()):  # it may be gone since the pointer came
            key = drawn()[at].key
            on_press(None if key is OTHER else key)  # type: ignore[misc]

    def middle() -> Child:
        if not donut or not drawn():
            return None
        return view(
            [
                text(text_of(total()), class_="text-xl font-semibold text-foreground"),
                text("Total", class_="text-xs text-muted-foreground"),
            ]
            if center is None
            else center,
            class_=CENTER_CLASS,
        )

    return frame.chart(
        plot(
            figure,
            lambda width, height: Axes(),
            tooltip=frame.tooltip(tip),
            on_hover=hovered.set,
            on_press_row=None if on_press is None else press,
            cross_line_class=None,
            accessibility_label=accessibility_label
            or (lambda: "Pie chart: " + ", ".join(s.title for s in slices())),
            accessibility_value=spoken,
            class_=frame.PLOT_CLASS,
            test_id=frame.plot_id(test_id),
        ),
        legend=frame.legend(lambda: [s[:3] for s in slices()], hidden, legend),
        over=middle,
        empty=lambda: not drawn(),
        class_=class_,
        test_id=test_id,
    )
