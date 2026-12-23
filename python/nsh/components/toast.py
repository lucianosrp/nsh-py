"""`toast`: a short message in the corner that goes away by itself.

Rust: src/toast.rs.
"""

from __future__ import annotations

from itertools import count
from typing import Literal

from nsh import _core
from nsh._element import Child, Element, Handler, Prop, props
from nsh.components.button import button
from nsh.primitives import text, view
from nsh.primitives.view import KIND as VIEW

CLASS = (
    "flex-row items-start gap-3 rounded-xl border border-border bg-popover p-4 shadow-lg "
    "transition duration-200"
)
"""A toast's own classes."""
HIDDEN_CLASS = "opacity-0 translate-y-4"
"""Where it fades in from and out to."""
MESSAGE_CLASS = "text-sm font-medium text-popover-foreground"
DESCRIPTION_CLASS = "text-sm text-muted-foreground"
MARK_CLASS = "size-5 items-center justify-center rounded-full"
MARK_TEXT_CLASS = "text-xs font-bold"
CLOSE_CLASS = "size-5 items-center justify-center rounded-md opacity-70 hover:opacity-100"

ACTION_CLASS = "-my-1.5"
"""The action's button is taller than the line it is on: this centers it there."""

ToastVariant = Literal["default", "success", "warning", "destructive"]
"""What `toast(variant=...)` accepts."""

VARIANTS: dict[str, tuple[str, str, str] | None] = {
    "default": None,
    "success": ("✓", "bg-emerald-600/15", "text-emerald-700 dark:text-emerald-400"),
    "warning": ("!", "bg-amber-500/20", "text-amber-700 dark:text-amber-400"),
    "destructive": ("✕", "bg-destructive/15", "text-destructive"),
}
"""Each variant's mark: its sign, and the classes of its circle and of the sign."""

LONGEST = 365 * 24 * 3600
"""Seconds. More than this, `math.inf` too, is as good as `None`."""

_ids = count(1)


class Toast:
    """A toast that was shown; `nsh.toast` returns it. Safe from any thread."""

    __slots__ = ("_id",)

    def __init__(self) -> None:
        self._id = next(_ids)

    def dismiss(self) -> None:
        """Take it away now. Does nothing if it is gone already."""
        _core.toast_dismiss(self._id)


def toast(
    message: Prop[str],
    *,
    description: Prop[str] | None = None,
    variant: ToastVariant = "default",
    action: tuple[str, Handler] | None = None,
    duration: float | None = 4.0,
) -> Toast:
    """Show `message` in the corner of the window for `duration` seconds.

    Call it from anywhere, a handler or a worker thread:

        nsh.toast("Saved")
        nsh.toast("Export failed", description=str(error), variant="destructive")
        nsh.toast("Deleted 3 files", action=("Undo", undo))

    `variant` is `"default"`, `"success"`, `"warning"` or `"destructive"`.
    `action` is a button, `(label, handler)`: pressing it takes the toast
    away, then runs the handler.

    With `duration=None` it stays until it is dismissed: by its ✕, a swipe
    to the right, Escape, or `dismiss()` on what `toast` returns. `message`
    and `description` can be callables, so one toast can follow a long job:

        busy = nsh.toast(lambda: f"Exported {done()} of {total}", duration=None)
        ...
        busy.dismiss()

    The newest three show at once, and their time stands still while the
    pointer is over them. With no app running, nothing happens.
    """
    if variant not in VARIANTS:
        raise ValueError(f"unknown toast variant {variant!r}; choose from {', '.join(VARIANTS)}")
    if duration is not None and not duration > 0:
        raise ValueError(f"duration must be more than 0 seconds, or None to stay, not {duration!r}")
    if duration is not None and duration > LONGEST:
        duration = None
    shown = Toast()

    def content() -> list[Child]:
        return [
            _mark(variant),
            view(
                text(message, class_=MESSAGE_CLASS),
                None if description is None else text(description, class_=DESCRIPTION_CLASS),
                class_="flex-1 gap-1",
            ),
            None if action is None else _action(shown, *action),
            Element(
                VIEW,
                props(
                    role="button",
                    accessibility_label="Dismiss",
                    on_press=shown.dismiss,
                    class_=CLOSE_CLASS,
                ),
                [text("✕", class_="text-xs text-muted-foreground")],
            ),
        ]

    def label() -> str:
        parts = (part() if callable(part) else part for part in (message, description))
        return ". ".join(str(part) for part in parts if part is not None)

    _core.toast_show(
        shown._id,
        content,
        label=label,
        seconds=duration,
        classes={"class_": CLASS, "hidden_class": HIDDEN_CLASS},
    )
    return shown


def _mark(variant: str) -> Child:
    mark = VARIANTS[variant]
    if mark is None:
        return None
    sign, circle, color = mark
    return view(
        text(sign, class_=f"{MARK_TEXT_CLASS} {color}"),
        class_=f"{MARK_CLASS} {circle}",
    )


def _action(shown: Toast, label: str, handler: Handler) -> Element:
    def press() -> None:
        shown.dismiss()
        handler()

    return button(label, on_press=press, variant="outline", size="sm", class_=ACTION_CLASS)
