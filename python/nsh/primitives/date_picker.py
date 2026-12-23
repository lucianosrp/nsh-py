"""`date_picker`: a day or a range of days, from a calendar.
Rust: src/elements/date_picker.rs."""

from __future__ import annotations

import calendar
import datetime as dt
from collections.abc import Callable, Mapping
from typing import Any

from nsh._element import Element, Prop, merge_class, props
from nsh._format import Format, formatter
from nsh.primitives._value import two_way
from nsh.primitives.popover import POPUP_HIDDEN_CLASS
from nsh.primitives.text import text
from nsh.primitives.view import view

KIND = "date_picker"

Day = dt.date
Range = tuple[dt.date, dt.date]
"""The first and the last day."""

ROOT_CLASS = (
    "flex-row items-center min-w-40 h-9 rounded-md border border-input bg-background "
    "text-foreground focus-within:border-ring"
)
"""The field's own classes; the caller's `class_` comes after and wins."""
TRIGGER_CLASS = "flex-1 h-full flex-row items-center gap-2 px-3 disabled:opacity-50"
ICON_CLASS = "w-3.5 h-3.5 rounded-[3px] border border-t-[4px] border-muted-foreground"
"""A small calendar."""
VALUE_CLASS = "flex-1 text-sm"
PLACEHOLDER_CLASS = f"{VALUE_CLASS} text-muted-foreground"
CLEAR_CLASS = "px-3 text-xs text-muted-foreground hover:text-foreground"
POPUP_CLASS = (
    "rounded-lg border border-border bg-popover text-popover-foreground shadow-lg "
    "transition duration-150"
)
CONTENT_CLASS = "flex-row"
PRESETS_CLASS = "p-2 gap-0.5 min-w-32 border-r border-border"
PRESET_CLASS = "px-2 py-1.5 rounded-sm text-sm hover:bg-accent"
CALENDAR_CLASS = "p-3 gap-2"
HEADER_CLASS = "gap-1"
MONTH_CLASS = "gap-0.5"
MONTHS_CLASS = "gap-4"
"""Between months side by side."""
ITEM_CLASS = (
    "group min-w-9 h-8 items-center justify-center rounded-md hover:bg-accent "
    "data-today:border data-today:border-input data-outside:opacity-40 disabled:opacity-30 "
    "focus-visible:border focus-visible:border-ring selected:bg-primary "
    "data-range-middle:bg-accent data-range-middle:rounded-none "
    "data-range-preview-middle:bg-accent data-range-preview-middle:rounded-none"
)
ITEM_TEXT_CLASS = (
    "text-sm group-selected:text-primary-foreground group-data-range-middle:text-accent-foreground"
)
LABEL_CLASS = "text-xs text-muted-foreground"


def date_picker(
    value: Prop[Day | None] | Prop[Range | None] = None,
    *,
    range: bool = False,  # noqa: A002
    min: Prop[Day] | None = None,  # noqa: A002
    max: Prop[Day] | None = None,  # noqa: A002
    presets: Prop[Mapping[str, Any]] | None = None,
    months: int = 1,
    placeholder: Prop[str] | None = None,
    format: Format | None = None,  # noqa: A002
    clearable: bool = False,
    on_change: Callable[[Any], Any] | None = None,
    disabled: Prop[bool] | None = None,
    accessibility_label: Prop[str] | None = None,
    class_: Prop[str] | None = None,
    test_id: str | None = None,
) -> Element:
    """Pick a day from a calendar, or with `range` a first and a last one.

        due = nsh.signal(date.today())
        nsh.date_picker(due, min=date.today())

        period = nsh.signal((date(2026, 1, 1), date(2026, 3, 31)))
        nsh.date_picker(period, range=True, months=2, presets={
            "Last quarter": (date(2025, 10, 1), date(2025, 12, 31)),
            "This quarter": (date(2026, 1, 1), date(2026, 3, 31)),
        })

    `value` is a `datetime.date`, or a `(first, last)` tuple of them with
    `range`, or `None`. A **signal** is two-way: picking sets it, then calls
    `on_change(value)`. A **callable** is controlled: picking only calls
    `on_change`. Anything else is the first value of a picker that keeps its
    own.

    Days before `min` and after `max` can't be picked. `presets` are buttons
    beside the calendar: a dict from their name to the value they set. A range
    that goes past `min` or `max` stops there, and one with no day to pick is
    left out.
    `months` show side by side. `clearable` adds a ✕ that empties the value.

    `format` prints a day: a format string (`"{:%d/%m/%Y}"`) or a function;
    the default is `Mar 1, 2026`. The days' and months' names are those of
    Python's `calendar`, in the current locale, and so is the day weeks
    start on (`calendar.setfirstweekday(calendar.SUNDAY)`).
    """
    if months < 1:
        raise ValueError(f"months must be at least 1, not {months!r}")
    given, change = two_way(value, on_change)
    if placeholder is None:
        placeholder = "Pick dates" if range else "Pick a date"

    def read() -> Any:
        now = given()
        return now if now is None or not range else tuple(now)  # a list will do

    def shown() -> str:
        now = read()
        if now is None:
            return placeholder() if callable(placeholder) else placeholder
        return _span(*now, format) if range else _day(now, format)

    def bound(day: Prop[Day] | None) -> Callable[[], Day | None]:
        return day if callable(day) else lambda: day

    first, last = bound(min), bound(max)

    def buttons() -> list[tuple[str, Any]]:
        out = []
        for name, preset in (presets() if callable(presets) else presets).items():
            if preset is None:  # no date is always one to pick
                out.append((name, None))
                continue
            days = _within(tuple(preset) if range else (preset, preset), first(), last())
            if days is not None:
                out.append((name, days if range else days[0]))
        return out

    return Element(
        KIND,
        props(
            value=read,
            range=range,
            first=first,
            last=last,
            presets=None if presets is None else buttons,
            months=months,
            clearable=clearable,
            on_change=change,
            disabled=disabled,
            accessibility_label=accessibility_label,
            first_day_of_week=(calendar.firstweekday() + 1) % 7,  # NSH counts from Sunday
            day_names=[calendar.day_abbr[day - 1][:2] for day in _WEEK],
            month_names=[calendar.month_abbr[month] for month in _YEAR],
            class_=merge_class(ROOT_CLASS, class_),
            clear_class=CLEAR_CLASS,
            popup_class=POPUP_CLASS,
            popup_hidden_class=POPUP_HIDDEN_CLASS,
            content_class=CONTENT_CLASS,
            presets_class=PRESETS_CLASS,
            preset_class=PRESET_CLASS,
            calendar_class=CALENDAR_CLASS,
            header_class=HEADER_CLASS,
            body_class=MONTH_CLASS if months == 1 else MONTHS_CLASS,
            month_class=MONTH_CLASS,
            item_class=ITEM_CLASS,
            item_text_class=ITEM_TEXT_CLASS,
            label_class=LABEL_CLASS,
        ),
        [
            view(
                view(class_=ICON_CLASS),
                text(shown, class_=lambda: PLACEHOLDER_CLASS if read() is None else VALUE_CLASS),
                class_=TRIGGER_CLASS,
                test_id=test_id,
            )
        ],
    )


def _within(days: Range, first: Day | None, last: Day | None) -> Range | None:
    """The part of `days` from `first` to `last`; `None` when there is none."""
    start, end = days
    start = start if first is None else max(start, first)
    end = end if last is None else min(end, last)
    return (start, end) if start <= end else None


_WEEK = tuple(range(7))
_YEAR = tuple(range(1, 13))


def _day(day: Day, format: Format | None, *, year: bool = True) -> str:  # noqa: A002
    if format is not None:
        return formatter(format)(day)
    return f"{day:%b} {day.day}, {day.year}" if year else f"{day:%b} {day.day}"


def _span(first: Day, last: Day, format: Format | None) -> str:  # noqa: A002
    """`Mar 1 – Mar 31, 2026`: the year once when it's the same."""
    if first == last:
        return _day(first, format)
    return f"{_day(first, format, year=first.year != last.year)} – {_day(last, format)}"
