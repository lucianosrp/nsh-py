"""`split_view`: panes with handles between them to resize.
Rust: src/elements/split_view.rs."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from nsh._element import Child, Element, Prop, merge_class, props
from nsh._signals import Signal
from nsh.primitives._value import two_way

KIND = "split_view"

CLASS = "flex-1 min-h-0"
"""The split view's own classes; the caller's `class_` comes after and wins."""
PANE_CLASS = "overflow-hidden"
HANDLE_CLASS = (
    "bg-border group-hover:bg-ring group-active:bg-ring group-focus-visible:bg-ring transition"
)
THUMB_CLASS = (
    "h-6 w-1 rounded-full bg-muted-foreground opacity-0 group-hover:opacity-60 "
    "group-focus-visible:opacity-60 transition"
)
"""The grip that shows on a handle under the pointer."""

Sizes = Sequence[float | None]


def split_view(
    *panes: Child,
    sizes: Signal[Sizes] | Callable[[], Sizes] | Sizes | None = None,
    min_size: float | Sequence[float] = 80,
    vertical: bool = False,
    on_resize: Callable[[list[float | None]], Any] | None = None,
    class_: Prop[str] | None = None,
    test_id: str | None = None,
) -> Element:
    """Two panes or more side by side (or stacked, when `vertical`), with
    handles between them that the user drags.

        nsh.split_view(sidebar(), content(), sizes=[240, None])

    `sizes` has the width (or height) of each pane in points, and `None` for
    the ones that share what is left; the default is to share it all. A
    **signal** is two-way: after a drag it holds the new sizes, with a `None`
    for the pane that still takes what is left, and `on_resize(sizes)` is
    called. Save them to open the app as it was. A **callable** is
    controlled: a drag only calls `on_resize`. No pane gets smaller than
    `min_size`, one number or one for each. On Windows and Linux the arrow
    keys move a handle too, once Tab is on it.

    It fills its parent, and each pane its part: give a pane that scrolls
    or stretches `class_="flex-1"`.
    """
    if len(panes) < 2:
        raise ValueError(f"nsh.split_view needs at least two panes, not {len(panes)}")
    least = [min_size] * len(panes) if isinstance(min_size, (int, float)) else list(min_size)
    read, change = two_way([None] * len(panes) if sizes is None else sizes, on_resize)

    def one_each(given: Sequence[Any], name: str) -> Sequence[Any]:
        if len(given) != len(panes):
            raise ValueError(f"nsh.split_view has {len(panes)} panes, but {len(given)} {name}")
        return given

    one_each(least, "min_size")
    if isinstance(read, Signal):  # without following it: a drag must not make the panes again
        one_each(read.peek(), "sizes")

    def resized(now: list[float]) -> None:
        if change is not None:
            # The last pane without a size still takes what is left.
            free = max((i for i, size in enumerate(read()) if size is None), default=None)
            change([None if i == free else size for i, size in enumerate(now)])

    return Element(
        KIND,
        props(
            sizes=lambda: one_each(read(), "sizes"),
            min_sizes=least,
            vertical=vertical,
            on_resize=resized,
            class_=merge_class(CLASS, class_),
            pane_class=PANE_CLASS,
            handle_class=HANDLE_CLASS,
            thumb_class=THUMB_CLASS,
            test_id=test_id,
        ),
        list(panes),
    )
