"""Round numbers and round dates for an axis, and how dates print."""

from __future__ import annotations

import datetime as dt
import math
from collections.abc import Callable, Sequence

from nsh._data import moment

MINUTE, HOUR, DAY = 60.0, 3600.0, 86400.0

CLOCK = (1, 5, 15, 30, 60, 300, 900, 1800, HOUR, 3 * HOUR, 6 * HOUR, 12 * HOUR)
"""The steps between ticks shorter than a day, in seconds."""
MONTHS = (1, 3, 6)


def step_of(span: float, count: int) -> float:
    """The round step (1, 2 or 5 times a power of ten) that splits `span`
    into the closest to `count` parts, as d3 has it."""
    rough = span / max(count, 1)
    power = 10.0 ** math.floor(math.log10(rough))
    over = rough / power
    # The geometric means between 1, 2, 5 and 10.
    return power * (10 if over >= 7.07 else 5 if over >= 3.16 else 2 if over >= 1.41 else 1)


def numbers(low: float, high: float, count: int, *, whole: bool = False) -> list[float]:
    """The round numbers from `low` to `high`, about `count` of them. With
    `whole`, only whole ones (nobody sold half a chair), as long as there are
    two to tell the scale by."""
    if not low < high:
        return [low]
    whole = whole and math.floor(high) > math.ceil(low)
    step = _step(high - low, count, whole)
    first, last = math.ceil(low / step - 1e-9), math.floor(high / step + 1e-9)
    # Not first * step: 3 * 0.1 is 0.30000000000000004.
    places = max(0, -math.floor(math.log10(step)))
    return [round(i * step, places) for i in range(first, last + 1)]


def _step(span: float, count: int, whole: bool) -> float:
    step = step_of(span, count)
    return max(step, 1.0) if whole else step


def nice(low: float, high: float, count: int, *, whole: bool = False) -> tuple[float, float]:
    """`low` and `high` moved out to the next round numbers."""
    if low == high:
        around = abs(low) / 2 or 1
        low, high = low - around, high + around
    step = _step(high - low, count, whole)
    return math.floor(low / step + 1e-9) * step, math.ceil(high / step - 1e-9) * step


def dates(low: float, high: float, count: int) -> list[tuple[float, str]]:
    """The round moments from `low` to `high` (seconds since 1970), about
    `count` of them, with their texts."""
    span = high - low
    if span <= 0:
        return [(low, long_date([low])(low))]
    rough = span / max(count, 1)
    for step in CLOCK:
        if rough <= step:
            first = math.ceil(low / step)
            found = [i * step for i in range(first, math.floor(high / step) + 1)]
            return [(at, _clock(moment(at), step)) for at in found]
    for days in (1, 2, 7, 14):
        if rough <= days * DAY:
            # Weeks start on Mondays; 1970 did on a Thursday.
            shift = 3 if days >= 7 else 0
            first = math.ceil((low / DAY + shift) / days) * days - shift
            found = [day * DAY for day in range(first, math.floor(high / DAY) + 1, days)]
            return [(at, short_day(moment(at))) for at in found]
    months = next((m for m in MONTHS if rough <= m * 30.5 * DAY), None)
    if months is None:
        months = 12 * int(max(1, step_of(span / (365.25 * DAY), count)))
    start, end = moment(low), moment(high)
    at = math.ceil((start.year * 12 + start.month - 1) / months) * months
    out = []
    while at <= end.year * 12 + end.month - 1:
        day = dt.datetime(at // 12, at % 12 + 1, 1)
        if start <= day <= end:
            out.append(((day - dt.datetime(1970, 1, 1)).total_seconds(), _month(day)))
        at += months
    return out


def _clock(at: dt.datetime, step: float) -> str:
    if at.time() == dt.time():
        return short_day(at)
    return f"{at:%H:%M:%S}" if step < MINUTE else f"{at:%H:%M}"


def short_day(at: dt.datetime) -> str:
    return f"{at:%b} {at.day}"  # strftime has no portable day without a 0


def _month(at: dt.datetime) -> str:
    return str(at.year) if at.month == 1 else f"{at:%b}"


def _resolution(values: Sequence[float]) -> str:
    """How fine moments are: `"month"`, `"day"`, `"minute"` or `"second"`."""
    if any(v % MINUTE for v in values):
        return "second"
    if any(v % DAY for v in values):
        return "minute"
    return "month" if len(values) > 1 and all(moment(v).day == 1 for v in values) else "day"


def long_date(values: Sequence[float]) -> Callable[[float], str]:
    """How one of `values` prints on its own: `Mar 3, 2026`, `Mar 2026` when
    they are months, `Mar 3, 14:30` when they have a time of day."""
    some = [v for v in values[:1000] if v == v]
    resolution = _resolution(some)

    def text(value: float) -> str:
        at = moment(value)
        if resolution == "month":
            return f"{at:%b} {at.year}"
        if resolution == "day":
            return f"{short_day(at)}, {at.year}"
        return (
            f"{short_day(at)}, {at:%H:%M:%S}"
            if resolution == "second"
            else (f"{short_day(at)}, {at:%H:%M}")
        )

    return text


def short_dates(values: Sequence[float]) -> list[str]:
    """How `values` print side by side, under bars: as short as tells them
    apart."""
    resolution = _resolution(values)
    moments = [moment(v) for v in values]
    if resolution == "month":  # with the year where it changes
        texts, year = [], None
        for at in moments:
            alone = at.year == year or (year is not None and at.month == 1)
            texts.append(_month(at) if alone else f"{at:%b} {at.year}")
            year = at.year
        return texts
    if resolution == "day":
        texts = [short_day(at) for at in moments]
        if len(set(texts)) == len(texts):
            return texts
        return [f"{text}, {at.year}" for text, at in zip(texts, moments, strict=True)]
    form = "%H:%M:%S" if resolution == "second" else "%H:%M"
    one_day = moments[0].date() == moments[-1].date()
    return [at.strftime(form) if one_day else f"{short_day(at)} {at:{form}}" for at in moments]
