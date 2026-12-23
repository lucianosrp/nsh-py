"""`combobox`: choose from many options by typing.
Rust: src/elements/combobox.rs."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from nsh._element import Child, Element, Prop, merge_class, props
from nsh.primitives._value import two_way
from nsh.primitives.popover import POPUP_HIDDEN_CLASS
from nsh.primitives.text import text
from nsh.primitives.view import KIND as VIEW
from nsh.primitives.view import view

KIND = "combobox"

ROOT_CLASS = (
    "flex-row flex-wrap items-center gap-1 min-w-40 min-h-9 px-3 rounded-md "
    "border border-input bg-background focus-within:border-ring"
)
"""The field's own classes; the caller's `class_` comes after and wins."""
INPUT_CLASS = (
    "flex-1 min-w-16 h-8 text-sm text-foreground placeholder:text-muted-foreground "
    "disabled:opacity-50"
)
POPUP_CLASS = (
    "rounded-md border border-border bg-popover text-popover-foreground shadow-md "
    "transition duration-150"
)
LIST_CLASS = "p-1 max-h-72"
ITEM_CLASS = "px-2 py-1.5 rounded-sm text-sm focus:bg-accent focus:text-accent-foreground"
CHECK_CLASS = "text-xs"
"""The ✓ after an item that is chosen."""
EMPTY_CLASS = "px-3 py-2 text-sm text-muted-foreground"
BUTTON_CLASS = "px-1 text-xs text-muted-foreground hover:text-foreground"
CHIP_CLASS = "flex-row items-center gap-1 pl-2 pr-1 h-6 rounded bg-secondary"
CHIP_TEXT_CLASS = "text-xs text-secondary-foreground"


def combobox(
    value: Prop[str | None] | Prop[list[str]] = None,
    *,
    options: Sequence[str] | Callable[[], Sequence[str]],
    multiple: bool = False,
    placeholder: Prop[str] = "Search…",
    empty: Child = "Nothing found",
    clearable: bool = False,
    on_change: Callable[[Any], Any] | None = None,
    disabled: Prop[bool] | None = None,
    accessibility_label: Prop[str] | None = None,
    class_: Prop[str] | None = None,
    test_id: str | None = None,
) -> Element:
    """Choose one of `options` by typing part of it, or several with
    `multiple`. For a handful of options, `nsh.select` is simpler.

        country = nsh.signal(None)
        nsh.combobox(country, options=COUNTRIES, placeholder="Country")

        tags = nsh.signal(["python"])
        nsh.combobox(tags, options=TAGS, multiple=True)

    `value` is a string (or `None`), and with `multiple` a list of them, in
    the order chosen, each shown as a chip with a ✕. A **signal** is two-way:
    choosing sets it, then calls `on_change(value)`. A **callable** is
    controlled: choosing only calls `on_change`. Anything else is the first
    value of a combobox that keeps its own.

    `options` are unique strings, or a callable returning them: only the ones
    in view are drawn, so there can be thousands. `empty` shows when none has
    what was typed. `clearable` adds a ✕ that empties the value. `class_`
    styles the field, after its defaults, and `test_id` finds it.
    """
    if multiple and value is None:
        value = []
    read, change = two_way(value, on_change)

    def chosen() -> list[str]:
        now = read()
        if multiple:
            return list(now or ())
        return [] if now is None else [now]

    def changed(values: list[str]) -> None:
        if change is not None:
            change(values if multiple else (values[0] if values else None))

    def hint() -> str:
        """The placeholder, which the chips take the place of."""
        return "" if chosen() else placeholder() if callable(placeholder) else placeholder

    def chip(name: str) -> Element:
        def remove() -> None:
            changed([other for other in chosen() if other != name])

        cross = Element(
            VIEW,
            props(role="button", accessibility_label=f"Remove {name}", on_press=remove),
            [text("✕", class_=BUTTON_CLASS)],
        )
        stuck = disabled() if callable(disabled) else disabled
        return view(text(name, class_=CHIP_TEXT_CLASS), None if stuck else cross, class_=CHIP_CLASS)

    return Element(
        KIND,
        props(
            value=chosen,
            options=options,
            multiple=multiple,
            clearable=clearable,
            placeholder=hint if multiple else placeholder,
            on_change=changed,
            disabled=disabled,
            accessibility_label=accessibility_label,
            chips=(lambda: list(map(chip, chosen()))) if multiple else None,
            empty=text(empty, class_=EMPTY_CLASS) if isinstance(empty, str) else empty,
            class_=merge_class(ROOT_CLASS, class_),
            input_class=INPUT_CLASS,
            popup_class=POPUP_CLASS,
            popup_hidden_class=POPUP_HIDDEN_CLASS,
            list_class=LIST_CLASS,
            item_class=ITEM_CLASS,
            check_class=CHECK_CLASS,
            clear_class=BUTTON_CLASS,
            test_id=test_id,
        ),
        [text("▾", class_="text-muted-foreground")],
    )
