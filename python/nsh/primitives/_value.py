"""What controls share: the value one shows and sets."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar

from nsh._element import Prop
from nsh._signals import Signal, signal

T = TypeVar("T")


def two_way(
    value: Prop[T], on_change: Callable[[T], Any] | None
) -> tuple[Callable[[], T], Callable[[T], Any] | None]:
    """The value of a control (a callable it binds) and what to call when the
    user changes it, from what the caller passed:

    - a signal: two-way, a change sets it, then calls `on_change`;
    - another callable: one-way, a change only calls `on_change`;
    - a value: the first one of a signal of the control's own.
    """
    if callable(value) and not isinstance(value, Signal):
        return value, on_change
    own = value if isinstance(value, Signal) else signal(value)
    if on_change is None:
        return own, own.set

    def changed(new: T) -> None:
        own.set(new)
        on_change(new)

    return own, changed
