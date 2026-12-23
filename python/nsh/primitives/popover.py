"""`popover`: a small panel at the element that opens it.
Rust: src/elements/popover.rs."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal, get_args

from nsh._element import Child, Element, Prop, merge_class, props
from nsh._signals import Signal
from nsh.primitives._value import two_way

KIND = "popover"

POPUP_CLASS = (
    "p-4 gap-3 rounded-lg border border-border bg-popover text-popover-foreground shadow-lg "
    "transition duration-150"
)
"""The panel's own classes; the caller's `class_` comes after and wins."""
POPUP_HIDDEN_CLASS = "opacity-0 scale-95"
"""Where the panel fades in from and out to."""

Placement = Literal["top", "bottom", "left", "right"]
"""The side of the trigger a popup goes on."""

Align = Literal["start", "center", "end"]
"""How a popup lines up with its trigger along that side."""


def popover(
    trigger: Element,
    *children: Child,
    open: Signal[bool] | Callable[[], bool] | bool = False,  # noqa: A002
    placement: Placement = "bottom",
    align: Align = "center",
    on_open_change: Callable[[bool], Any] | None = None,
    class_: Prop[str] | None = None,
    test_id: str | None = None,
) -> Element:
    """A panel with `children` that pressing `trigger` opens and closes.

        nsh.popover(
            nsh.button("Filters", variant="outline"),
            nsh.text("Status"),
            nsh.select(status, options=["All", "Open", "Done"]),
            class_="w-64",
        )

    A press outside and Escape close it too. It shows over everything, on
    the `placement` side of the trigger, or on the other one when only that
    has room. The children are made each time it opens.

    `open` is a **signal** to open and close it from code (it's two-way), a
    **callable** the app controls it with, or whether it starts open.
    `on_open_change(open)` runs after the user opened or closed it.

        is_open = nsh.signal(False)
        nsh.popover(
            nsh.button("Rename"),
            nsh.input(name),
            nsh.button("Done", on_press=lambda: is_open.set(False)),
            open=is_open,
        )

    `class_` styles the panel, after its defaults, and `test_id` finds it.
    """
    for name, given, choices in (("placement", placement, Placement), ("align", align, Align)):
        if given not in get_args(choices):
            raise ValueError(f"{name} must be one of {get_args(choices)!r}, not {given!r}")
    is_open, changed = two_way(open, on_open_change)
    return Element(
        KIND,
        props(
            trigger=trigger,
            open=is_open,
            on_open_change=changed,
            placement=placement,
            align=align,
            class_=merge_class(POPUP_CLASS, class_),
            hidden_class=POPUP_HIDDEN_CLASS,
            test_id=test_id,
        ),
        list(children),
    )
