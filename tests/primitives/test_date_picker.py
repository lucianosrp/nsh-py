"""The date picker: a day, a range, presets and bounds."""

import calendar
import datetime as dt

import pytest

import nsh
from nsh.testing import open

MARCH_18 = dt.date(2026, 3, 18)


def picker(*args, **options):
    return open(lambda: nsh.date_picker(*args, test_id="day", **options), desktop=True)


def test_picking_a_day_sets_the_signal_and_closes():
    due, picked = nsh.signal(MARCH_18), []
    with picker(due, on_change=picked.append) as app:
        assert app.texts() == ["Mar 18, 2026"]
        app.press("id:day")
        assert app.shows("Mar") and app.shows("2026")
        assert app.texts()[5:12] == ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]
        app.press("text:20")
        app.wait_gone("text:Mo")
        assert app.texts() == ["Mar 20, 2026"]
        due.set(None)
        app.wait_for("Pick a date")
    assert picked == [dt.date(2026, 3, 20)]


def test_a_range_is_two_presses():
    period = nsh.signal(None)
    with picker(period, range=True) as app:
        assert app.shows("Pick dates")
        period.set((MARCH_18, MARCH_18))
        app.wait_for("Mar 18, 2026")
        app.press("id:day")
        app.press("text:10")
        assert period.peek() == (MARCH_18, MARCH_18)  # not before its end
        app.press("text:12")
        app.wait_gone("text:Mo")
        assert period.peek() == (dt.date(2026, 3, 10), dt.date(2026, 3, 12))
        assert app.texts() == ["Mar 10 – Mar 12, 2026"]
        period.set((dt.date(2025, 12, 30), dt.date(2026, 1, 2)))
        app.wait_for("Dec 30, 2025 – Jan 2, 2026")


def test_presets_and_clearing():
    q1 = (dt.date(2026, 1, 1), dt.date(2026, 3, 31))
    period = nsh.signal(None)
    with picker(period, range=True, presets={"First quarter": q1}, clearable=True) as app:
        app.press("id:day")
        app.press("First quarter")
        app.wait_gone("First quarter")
        assert period.peek() == q1
        app.press("role:button[Clear]")
        assert period.peek() is None
        assert app.shows("Pick dates")


def test_days_out_of_bounds_cant_be_picked():
    due = nsh.signal(MARCH_18)
    with picker(due, min=dt.date(2026, 3, 16), max=lambda: dt.date(2026, 3, 20)) as app:
        app.press("id:day")
        for day in ("15", "21"):
            with pytest.raises(RuntimeError):
                app.press(f"text:{day}")
        app.press("text:16")
        assert due.peek() == dt.date(2026, 3, 16)


def test_presets_stay_in_bounds():
    day = lambda *at: dt.date(2026, *at)  # noqa: E731
    period = nsh.signal(None)
    presets = {
        "This year": (day(1, 1), day(12, 31)),
        "Next month": (day(4, 1), day(4, 30)),
        "Any time": None,
    }
    options = {"range": True, "min": day(2, 1), "max": day(3, 18), "presets": presets}
    with picker(period, **options) as app:
        app.press("id:day")
        assert app.shows("Any time") and not app.shows("Next month")
        app.press("This year")
        assert period.peek() == (day(2, 1), day(3, 18))
    with picker(None, max=day(3, 1), presets={"Then": day(3, 1), "Now": day(3, 2)}) as app:
        app.press("id:day")
        assert app.shows("Then") and not app.shows("Now")


def test_a_range_can_be_a_list():
    with picker([dt.date(2026, 3, 1), dt.date(2026, 3, 4)], range=True) as app:
        assert app.texts() == ["Mar 1 – Mar 4, 2026"]
        app.press("id:day")
        assert app.shows("Mo")


def test_months_side_by_side_and_formats():
    with picker(MARCH_18, months=2, format="{:%d/%m/%Y}") as app:
        assert app.texts() == ["18/03/2026"]
        app.press("id:day")
        assert app.shows("Mar 2026") and app.shows("Apr 2026")
    with pytest.raises(ValueError, match="months must be at least 1"):
        nsh.date_picker(months=0)


def test_weeks_start_as_pythons_do():
    calendar.setfirstweekday(calendar.SUNDAY)
    try:
        with picker(MARCH_18) as app:
            app.press("id:day")
            assert app.texts()[5:7] == ["Su", "Mo"]
    finally:
        calendar.setfirstweekday(calendar.MONDAY)


def test_a_callable_is_controlled_and_disabled_stays_shut():
    asked = []
    with picker(lambda: MARCH_18, on_change=asked.append) as app:
        app.press("id:day")
        app.press("text:20")
        app.wait_gone("text:Mo")
        assert asked == [dt.date(2026, 3, 20)]
        assert app.texts() == ["Mar 18, 2026"]
    with picker(MARCH_18, disabled=True) as app:
        with pytest.raises(RuntimeError):
            app.press("id:day")
        assert app.texts() == ["Mar 18, 2026"]
