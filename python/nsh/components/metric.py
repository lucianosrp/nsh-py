"""`metric`: one number that matters, how it changed, and how it got there."""

from __future__ import annotations

import math
from array import array
from collections.abc import Callable
from typing import Any, Literal, get_args

from nsh import _core, _data
from nsh._charts.colors import PALETTE, Color, color_of, wash
from nsh._element import Child, Element, Prop, merge_class
from nsh._format import Format, formatter, grouped, is_missing, is_number, show
from nsh._signals import computed
from nsh.primitives import text, view
from nsh.primitives.plot import Axes, Axis, Figure, Mark, plot

CLASS = "rounded-xl border border-border bg-card p-4 gap-1"
"""The metric's own classes; the caller's `class_` comes after and wins."""
LABEL_CLASS = "text-sm text-muted-foreground"
VALUE_CLASS = "text-2xl font-semibold text-card-foreground"
GOOD_CLASS = "text-emerald-700 dark:text-emerald-400"
BAD_CLASS = "text-rose-700 dark:text-rose-400"
SAME_CLASS = "text-muted-foreground"
"""The change's colours, dark enough to read on the light card."""

Better = Literal["up", "down"]
"""Which way is good news."""


def metric(
    label: Prop[str],
    value: Prop[Any],
    *,
    delta: Prop[Any] = None,
    better: Better | None = "up",
    caption: Prop[str] | None = None,
    trend: Any = None,
    format: Format | None = None,  # noqa: A002
    delta_format: Format | None = None,
    color: str | None = None,
    class_: Prop[str] | None = None,
    test_id: str | None = None,
) -> Element:
    """A number to read at a glance: `label`, `value` and how it moved.

        nsh.metric("Revenue", 48_250, format="${:,.0f}", delta=0.12, delta_format="{:.0%}")
        nsh.metric("Errors", errors, delta=change, better="down", caption="vs last week")
        nsh.metric("Visitors", lambda: total(), trend=visits)   # with a small line

    `value` and `delta` are numbers, printed by `format` and `delta_format`
    (or grouped, `12,480`), or strings that show as they are. Either can be a
    callable, and follows it.

    `delta` gets an arrow for its direction and a colour for whether that is
    `better`: `"up"` (more is good), `"down"` (less is, as for costs and
    errors), or `None` for neither. `caption` is a few words after it.

    `trend` draws a small line under them: a list of numbers, a DataFrame
    column, or a callable returning one. `color` is the line's.
    """
    if better not in (*get_args(Better), None):
        raise ValueError(f"better must be one of {get_args(Better)!r} or None, not {better!r}")
    of_value, of_delta = formatter(format, grouped), formatter(delta_format, grouped)

    def value_text() -> str:
        now = value() if callable(value) else value
        return now if isinstance(now, str) else show(now, of_value)

    def change() -> Child:
        now = delta() if callable(delta) else delta
        if is_missing(now) and caption is None:
            return None
        return view(
            None if is_missing(now) else _change(now, of_delta, better),
            None if caption is None else text(caption, class_="text-xs text-muted-foreground"),
            class_="flex-row flex-wrap items-center gap-x-1.5",
        )

    return view(
        text(label, class_=LABEL_CLASS),
        text(value_text if callable(value) else value_text(), class_=VALUE_CLASS),
        change if callable(delta) else change(),
        None
        if trend is None
        else _sparkline(trend, PALETTE[0] if color is None else color_of(color)),
        class_=merge_class(CLASS, class_),
        test_id=test_id,
    )


def _change(now: Any, text_of: Callable[[Any], str], better: Better | None) -> Element:
    """`▲ 12%`, coloured by whether it is good news."""
    if is_number(now):
        down, said = now < 0, text_of(abs(now))
    else:
        said = str(now).strip()
        down, said = said[:1] in "-−", said.lstrip("+-−")
    # What prints as 0 is no change, even if it is 0.001.
    nothing = not set("123456789") & set(said) and now not in (math.inf, -math.inf)
    way = 0 if nothing else -1 if down else 1
    arrow = {1: "▲", -1: "▼", 0: "="}[way]
    good = way * {"up": 1, "down": -1, None: 0}[better]
    class_ = GOOD_CLASS if good > 0 else BAD_CLASS if good < 0 else SAME_CLASS
    return text(f"{arrow} {said}", class_=f"text-xs font-medium {class_}")


def _sparkline(trend: Any, color: Color) -> Element:
    """A line with nothing around it: only its shape says something."""

    @computed
    def columns() -> list[bytes]:
        """Where each point goes, and its value."""
        data = _data.read(trend() if callable(trend) else trend, who="nsh.metric")
        numbers = [c for c in data.columns if c.kind == "number"]
        if not numbers:
            return [b"", b""]
        found = [array("d", range(len(data))).tobytes(), numbers[-1].floats()]
        rows = _core.decimate(found[1:], 100)
        return found if rows is None else _core.gather(found, rows)

    def figure() -> Figure:
        return Figure(
            columns(),
            [
                Mark("area", 1, fill_class=wash(color)),
                Mark("line", 1, f"stroke-2 {color.paint('stroke')}"),
            ],
            x=0,
        )

    def axes(width: float, height: float) -> Axes:
        low, high, _ = _core.extent(columns()[1:]) or (0.0, 1.0, False)
        # The line's own thickness must not be cut at its ends.
        return Axes(
            Axis(), Axis(domain=(low, high) if low < high else (low - 1, high + 1)), 0, 0, 2, 1
        )

    return plot(figure, axes, interactive=False, class_="h-10 mt-2")
