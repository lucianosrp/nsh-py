"""`plot`: the drawing area charts are made of. Rust: src/elements/plot.rs.

For whoever writes a chart: apps use `nsh.line_chart` and its siblings
(`nsh/components/`), which add the look, the legend and the tooltip.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal, NamedTuple

from nsh._element import Child, Element, Prop, props

KIND = "plot"

GRID_CLASS = "stroke-border"
TICK_CLASS = "text-xs text-muted-foreground"
CROSS_LINE_CLASS = "w-px bg-foreground/20"
TICK_SIZE = 12.0
"""The font size of `TICK_CLASS`, in points: what tick texts are measured in."""


class Mark(NamedTuple):
    """One layer of a plot. `y`, `base` and `size` are the numbers of the
    figure's columns that hold them, a value per row."""

    kind: Literal["line", "area", "bar", "dot", "pie"]
    y: int
    class_: str = ""
    """How it is painted: `fill-*` and `stroke-*`."""
    base: int | None = None
    """Where a bar or an area starts, instead of at 0 or the bottom."""
    size: int | None = None
    """How big a dot is, by area."""
    stack: str | None = None
    """Bars of the same stack stand on one another."""
    fill_class: str | None = None
    """An area's background: `bg-*`, which can be a gradient."""
    dot_class: str | None = None
    """The dot shown under the pointer; a bar's texts."""
    row_classes: list[str] | None = None
    """The classes of each slice of a pie."""
    labels: list[str] | None = None
    """The text at the end of each bar."""
    curve: str = "linear"
    radii: tuple[float, float, float, float] = (0, 0, 0, 0)
    """A bar's corners: top left, top right, bottom right, bottom left."""
    inner_radius: float = 0
    """The hole of a pie, as a share of its radius."""


class Figure(NamedTuple):
    """What is drawn: columns of float64s of one length, and the marks."""

    columns: list[bytes]
    marks: list[Mark]
    x: int | None = None
    """The column that places rows on a linear x axis."""


class Axis(NamedTuple):
    """How one direction is laid out."""

    scale: Literal["linear", "band"] = "linear"
    """Values in proportion, or a band per row in order."""
    domain: tuple[float, float] | None = None
    ticks: list[tuple[float, str]] = []  # noqa: RUF012 (never changed)
    """`(value or row number, text)`."""
    grid: bool = False
    gap: float = 0.3
    """What bands leave between them, as a share of each."""
    max_band: float | None = None


class Axes(NamedTuple):
    """Both axes, and the room around the drawing for their texts."""

    x: Axis = Axis()
    y: Axis = Axis()
    left: float = 0
    right: float = 0
    top: float = 0
    bottom: float = 0


def plot(
    figure: Callable[[], Figure],
    axes: Callable[[float, float], Axes],
    *,
    tooltip: Child = None,
    tooltip_placement: Literal["top", "pointer"] = "pointer",
    on_hover: Callable[[int | None], Any] | None = None,
    on_press_row: Callable[[int], Any] | None = None,
    interactive: bool = True,
    animate: bool = True,
    cross_line_class: str | None = CROSS_LINE_CLASS,
    grid_class: str = GRID_CLASS,
    tick_class: str = TICK_CLASS,
    accessibility_label: Prop[str] | None = None,
    accessibility_value: Callable[[], str | None] | None = None,
    class_: Prop[str] | None = None,
    test_id: str | None = None,
) -> Element:
    """Draws `figure()` along `axes(width, height)`.

    Both run again when the signals they read change, and `axes` also when
    the plot gets another size, so it can fit the ticks to the room.
    `tooltip` shows over the row under the pointer, whose number `on_hover`
    is called with (`None` once it leaves). It fills the box `class_` gives
    it, which needs a height.
    """
    return Element(
        KIND,
        props(
            figure=figure,
            axes=axes,
            tooltip=tooltip_placement,
            on_hover=on_hover,
            on_press_row=on_press_row,
            interactive=interactive,
            animate=animate,
            cross_line_class=cross_line_class,
            grid_class=grid_class,
            tick_class=tick_class,
            accessibility_label=accessibility_label,
            accessibility_value=accessibility_value,
            class_=class_,
            test_id=test_id,
        ),
        [tooltip],
    )
