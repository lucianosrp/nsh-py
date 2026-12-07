"""`button`: a pressable, styled view with a label."""

from __future__ import annotations

from typing import Literal

from nsh._element import Element, Handler, Prop, merge_class, props
from nsh.primitives import text
from nsh.primitives.view import KIND as VIEW

_BASE_CLASS = "flex-row items-center justify-center rounded-md"
_STATE_CLASS = "active:opacity-80 disabled:opacity-50"
_LABEL_BASE_CLASS = "font-medium"

ButtonVariant = Literal["default", "secondary", "outline", "ghost", "destructive"]
"""What `button(variant=...)` accepts."""

ButtonSize = Literal["sm", "md", "lg"]
"""What `button(size=...)` accepts."""

_VARIANTS = {
    "default": ("bg-primary hover:opacity-90", "text-primary-foreground"),
    "secondary": ("bg-secondary hover:bg-secondary/80", "text-secondary-foreground"),
    "outline": ("border border-input bg-background hover:bg-accent", "text-foreground"),
    "ghost": ("hover:bg-accent", "text-foreground"),
    # NSH's theme has no `destructive-foreground` token, so use white like `badge`.
    "destructive": ("bg-destructive hover:bg-destructive/90", "text-white"),
}
"""Each variant's surface classes (including its one hover effect) and label colour."""

_SIZES = {
    "sm": ("px-3 py-1.5", "text-xs"),
    "md": ("px-4 py-2", "text-sm"),
    "lg": ("px-8 py-3", "text-base"),
}
"""Each size's padding and label text size."""


def _classes(variant: str, size: str) -> tuple[str, str]:
    surface_class, label_color = _VARIANTS[variant]
    padding, text_size = _SIZES[size]
    return (
        f"{_BASE_CLASS} {padding} {surface_class} {_STATE_CLASS}",
        f"{text_size} {_LABEL_BASE_CLASS} {label_color}",
    )


CLASS, LABEL_CLASS = _classes("default", "md")
"""The default button's own classes and its label's; the caller's `class_` comes after and wins."""


def button(
    label: Prop[str],
    *,
    on_press: Handler | None = None,
    variant: ButtonVariant = "default",
    size: ButtonSize = "md",
    class_: Prop[str] | None = None,
    test_id: str | None = None,
) -> Element:
    """A button showing `label`; `on_press` runs when it is pressed.

    `variant` is `"default"`, `"secondary"`, `"outline"`, `"ghost"`, or
    `"destructive"`. `size` is `"sm"`, `"md"`, or `"lg"` and sets the padding
    and the label's text size. `label` takes a string or a callable (a
    binding). `class_` adds Tailwind classes after the default look, so they
    win; it can also be a binding.

        nsh.button("Save", on_press=save)
        nsh.button("Delete", variant="destructive", size="sm")

    Raises `ValueError` for an unknown variant or size.
    """
    if variant not in _VARIANTS:
        raise ValueError(f"Unknown button variant {variant!r}; choose from {', '.join(_VARIANTS)}")
    if size not in _SIZES:
        raise ValueError(f"Unknown button size {size!r}; choose from {', '.join(_SIZES)}")

    button_class, label_class = _classes(variant, size)
    return Element(
        VIEW,
        props(
            class_=merge_class(button_class, class_),
            on_press=on_press,
            role="button",
            test_id=test_id,
        ),
        [text(label, class_=label_class)],
    )
