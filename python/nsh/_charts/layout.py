"""Room for the texts of an axis."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from itertools import pairwise
from typing import Any

from nsh import _core
from nsh._charts import ticks
from nsh._data import moment
from nsh._format import Format, along_axis, formatter, number_formatter
from nsh.primitives.plot import TICK_SIZE, Axis

ROW_ROOM = 44
"""About how far apart the ticks of an upright axis are, in points."""
COLUMN_ROOM = 72
"""The least two ticks along the bottom are apart."""
TICK_GAP = 16
"""The least room between two texts along the bottom."""
LABEL_GAP = 8
"""Between the texts of an upright axis and the plot, and between names."""
SHORTEST = 40
"""Names closer than this along the bottom are left out rather than cut."""
TOP = 8
"""The room over the plot: half of the line the topmost tick's text takes."""
BOTTOM = 24
"""The room under the plot for a line of text."""


def width_of(texts: Sequence[str]) -> float:
    """The width of the widest text of an axis."""
    return _core.text_width(list(texts), TICK_SIZE)


def value_axis(
    extent: tuple[float, float, bool],
    room: float,
    format: Format | None,  # noqa: A002
    *,
    fixed: tuple[float, float] | None = None,
    upright: bool = True,
    places: bool = False,
) -> Axis:
    """An axis of values, of what `_core.extent` says of them, that starts and
    ends on round numbers, or at `fixed`. `places` is as in `along_axis`."""
    count = max(2, int(room / (ROW_ROOM if upright else COLUMN_ROOM)))
    low, high, whole = extent
    low, high = fixed or ticks.nice(low, high, count, whole=whole)
    at = ticks.numbers(low, high, count, whole=whole)
    if format is None:
        texts = along_axis(at, places=places)
    else:
        texts = list(map(number_formatter(format), at))
    found = list(zip(at, texts, strict=True))
    if not upright:  # the texts are side by side: every second, third... that fits
        middles = [(value - low) / (high - low) * room for value in at]
        widest, step = width_of(texts), 1
        while not _fit(middles[::step], widest, room, TICK_GAP):
            step += 1
        found = found[::step]
    return Axis("linear", (low, high), found, grid=True)


def along_axis_of(
    kind: str,
    extent: tuple[float, float, bool],
    room: float,
    format: Format | None,  # noqa: A002
) -> Axis:
    """The axis along the bottom, from edge to edge, with as many round
    numbers or dates as there is room for."""
    low, high, whole = extent
    if low == high:  # one point: in the middle
        around = ticks.DAY / 2 if kind == "time" else 1.0
        low, high = low - around, high + around
    text_of: Callable[[Any], str] | None = None
    if format is not None:
        text_of = formatter(format) if kind == "time" else number_formatter(format)
    found: list[tuple[float, str]] = []
    for count in range(max(2, int(room / COLUMN_ROOM)), 0, -1):
        if kind == "time":
            found = ticks.dates(low, high, count)
            if text_of is not None:
                found = [(at, text_of(moment(at))) for at, _ in found]
        else:
            at = ticks.numbers(low, high, count, whole=whole)
            texts = along_axis(at, places=True) if text_of is None else list(map(text_of, at))
            found = list(zip(at, texts, strict=True))
        places = [(at - low) / (high - low) * room for at, _ in found]
        if _fit(places, width_of([text for _, text in found]), room, TICK_GAP):
            break
    return Axis("linear", (low, high), found)


def names_along(
    texts: Sequence[str], places: Sequence[float], room: float, *, cut: bool = True
) -> list[tuple[int, str]]:
    """Which of `texts`, one per row and centred at `places`, to write along
    the bottom: all of them if there is room, or all of them `cut` short if
    that still tells them apart, or every second, third... of them."""
    widest = width_of(texts)
    if _fit(places, widest, room, LABEL_GAP):
        return list(enumerate(texts))
    apart = room / len(texts)
    if cut and apart >= SHORTEST:
        width = apart - LABEL_GAP
        while width > 0 and not _fit(places, width, room, LABEL_GAP):
            width -= LABEL_GAP
        short = [shorten(text, width) for text in texts]
        if len(set(short)) == len(set(texts)):
            return list(enumerate(short))
    if widest > room:
        texts, widest = [shorten(text, room) for text in texts], room
    step = max(2, math.ceil((widest + TICK_GAP) / apart))
    while not _fit(places[::step], widest, room, TICK_GAP):
        step += 1
    return list(enumerate(texts))[::step]


def _fit(places: Sequence[float], width: float, room: float, gap: float) -> bool:
    """Whether texts of `width` fit next to each other, each centred at its
    place, but moved in where it would stick out at an end."""
    starts = [max(0.0, min(at - width / 2, room - width)) for at in places]
    return all(after - before >= width + gap for before, after in pairwise(starts))


def shorten(text: str, room: float) -> str:
    """`text`, cut to end in "…" where it's wider than `room`."""
    width = width_of([text])
    if width <= room:
        return text
    return text[: max(1, int(len(text) * room / width) - 1)].rstrip() + "…"
