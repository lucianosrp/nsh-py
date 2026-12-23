"""What surrounds a plot: the box, the legend, the tooltip, the empty state."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import Any, NamedTuple

from nsh._charts.colors import Color
from nsh._element import Child, Element, Prop, merge_class, props
from nsh._signals import Signal
from nsh.primitives import text, view
from nsh.primitives.view import KIND as VIEW

ROOT_CLASS = "h-64 min-h-0 gap-2"
"""A chart's own classes; the caller's `class_` comes after and wins."""
PLOT_CLASS = "flex-1 min-h-0 terminal:flex-none terminal:h-48"
"""The plot fills its chart. A terminal gives a box the height of what is in
it, so there the plot has a height of its own."""
LEGEND_CLASS = "flex-row flex-wrap gap-x-4 gap-y-1"
LEGEND_ITEM_CLASS = "flex-row items-center gap-1.5"
SWATCH_CLASS = "size-2.5 rounded-[3px]"
TOOLTIP_CLASS = "min-w-32 gap-1 rounded-lg border border-border bg-popover px-3 py-2 shadow-md"
EMPTY_CLASS = "absolute inset-0 items-center justify-center"


class Line(NamedTuple):
    """A row of a tooltip."""

    title: str
    text: str
    color: Color | None = None


class Tip(NamedTuple):
    """What a tooltip says."""

    title: str
    lines: Sequence[Line]

    def spoken(self) -> str:
        """The same, for a screen reader."""
        said = ", ".join(f"{line.title}: {line.text}" for line in self.lines)
        return f"{self.title}: {said}" if self.title else said


def chart(
    plot: Element,
    *,
    legend: Child,
    empty: Callable[[], bool],
    class_: Prop[str] | None,
    test_id: str | None,
    over: Child = None,
    above: Child = None,
    below: Child = None,
) -> Element:
    """`plot` in its box, under its legend, with `over` on top of it, and
    `above` and `below` against its edges."""
    return view(
        legend,
        above,
        view(
            plot,
            over,
            lambda: (
                view(text("No data", class_="text-sm text-muted-foreground"), class_=EMPTY_CLASS)
                if empty()
                else None
            ),
            class_="flex-1 min-h-0",
        ),
        below,
        class_=merge_class(ROOT_CLASS, class_),
        test_id=test_id,
    )


def plot_id(test_id: str | None) -> str | None:
    """The test id of the plot alone: what a test points at or presses."""
    return None if test_id is None else f"{test_id}-plot"


def off(hidden: frozenset[Any], keys: Iterable[Any]) -> frozenset[Any]:
    """Which of the series `keys` are `hidden`. None are when that would be
    all of them: the ones that were left may be gone from the data."""
    keys = frozenset(keys)
    return frozenset() if keys <= hidden else keys & hidden


def legend(
    entries: Callable[[], Sequence[tuple[Any, str, Color]]],
    hidden: Signal[frozenset[Any]],
    show: bool | None,
) -> Child:
    """The series `(key, title, colour)` by name; pressing one hides it or
    brings it back. `show=None` is for two or more."""

    def gone() -> frozenset[Any]:
        return off(hidden(), (key for key, _, _ in entries()))

    def toggle(key: Any) -> None:
        keys = {entry[0] for entry in entries()}
        now = gone() ^ {key}
        if now != keys:  # the last one stays: a chart of nothing helps nobody
            hidden.set(hidden.peek() - keys | now)

    def item(key: Any, title: str, color: Color) -> Element:
        return Element(
            VIEW,
            props(class_=LEGEND_ITEM_CLASS, role="button", on_press=lambda: toggle(key)),
            [
                view(class_=lambda: f"{SWATCH_CLASS} {_swatch(color, key in gone())}"),
                text(title, class_=lambda: _legend_text(key in gone())),
            ],
        )

    def items() -> Child:
        shown = entries()
        if not (len(shown) > 1 if show is None else show and shown):
            return None
        return view(*(item(*entry) for entry in shown), class_=LEGEND_CLASS)

    return items


def _legend_text(off: bool) -> str:
    return f"text-xs text-muted-foreground{'/50' if off else ''}"


def _swatch(color: Color, off: bool) -> str:
    return "bg-muted-foreground/30" if off else color.paint("bg")


def tooltip(tip: Callable[[], Tip | None]) -> Element:
    """The box at the pointer."""

    def content() -> Child:
        now = tip()
        if now is None:
            return None
        return [
            text(now.title, class_="text-xs font-medium text-popover-foreground")
            if now.title
            else None,
            *(
                view(
                    line.color and view(class_=f"{SWATCH_CLASS} {line.color.paint('bg')}"),
                    text(line.title, class_="flex-1 text-xs text-muted-foreground"),
                    text(line.text, class_="pl-4 text-xs font-medium text-popover-foreground"),
                    class_=LEGEND_ITEM_CLASS,
                )
                for line in now.lines
            ),
        ]

    # Rows can go while the pointer rests on one: no box around nothing.
    return view(content, class_=lambda: "hidden" if tip() is None else TOOLTIP_CLASS)
