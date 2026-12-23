"""The line chart: axes, series, tooltip, legend and following data."""

import datetime as dt
import logging

import pytest

import nsh
from nsh.testing import open

DAYS = [dt.date(2026, 3, day) for day in (1, 2, 3)]
SALES = {"day": DAYS, "revenue": [1000, 2500, 1500], "cost": [800, 900, 1000]}


def chart(app_or_element, **options):
    return open(app_or_element, size=(600, 400), desktop=True, **options)


def test_axes_and_legend():
    with chart(lambda: nsh.line_chart(SALES, labels={"revenue": "Revenue"})) as app:
        assert app.texts() == ["Revenue", "cost", *app.texts()[2:]]
        for text in ("Mar 1", "Mar 2", "Mar 3", "500", "2,500"):
            assert app.shows(text)


def test_one_series_needs_no_legend():
    with chart(lambda: nsh.line_chart(SALES, y="revenue")) as app:
        assert not app.shows("revenue")
    with chart(lambda: nsh.line_chart(SALES, y="revenue", legend=True)) as app:
        assert app.shows("revenue")


def test_the_tooltip_has_the_values_under_the_pointer():
    with chart(lambda: nsh.line_chart(SALES, format="${:,.0f}", test_id="c")) as app:
        app.hover("id:c-plot")
        assert app.texts()[-5:] == ["Mar 2, 2026", "revenue", "$2,500", "cost", "$900"]


def test_a_missing_value_shows_as_one():
    with chart(lambda: nsh.line_chart({"n": [1, 2, 3], "m": [1, None, 3]}, test_id="c")) as app:
        app.hover("id:c-plot")
        assert app.texts()[-5:] == ["1", "n", "2", "m", "—"]


def test_pressing_a_name_hides_its_line_and_the_axis_fits_the_rest():
    data = {"small": [1, 2, 3], "big": [100, 200, 300]}
    with chart(lambda: nsh.line_chart(data, test_id="c")) as app:
        assert app.shows("300")
        app.press("role:button[big]")
        app.hover("id:c-plot")
        assert app.shows("3") and not app.shows("300") and not app.shows("200")
        app.press("role:button[small]")  # the last one stays
        assert app.shows("3")
        app.press("role:button[big]")
        assert app.shows("300")


def test_it_follows_its_data():
    data = nsh.signal([1, 2, 3])
    with chart(lambda: nsh.line_chart(data)) as app:
        assert app.shows("3")
        data.set([1000, 5000])
        app.wait_for("text:5,000")
        data.set([])
        app.wait_for("No data")


def test_on_press_has_the_x_under_the_pointer():
    pressed = []
    with chart(lambda: nsh.line_chart(SALES, on_press=pressed.append, test_id="c")) as app:
        app.press("id:c-plot")
        app.hover("id:c-plot")
        app.press("id:c-plot")
    assert pressed == [dt.date(2026, 3, 2)]


def test_a_press_after_the_row_is_gone_does_nothing(caplog):
    data, pressed = nsh.signal([1, 2, 3, 4, 5, 6]), []
    with chart(lambda: nsh.line_chart(data, on_press=pressed.append, test_id="c")) as app:
        app.hover("id:c-plot")
        data.set([10])
        app.wait_for("text:10")
        app.press("id:c-plot")
    assert not caplog.records
    assert pressed in ([], [0])


def test_hiding_a_line_and_filtering_out_the_others_leaves_it():
    data = nsh.signal(SALES)
    with chart(lambda: nsh.line_chart(data)) as app:
        app.press("role:button[cost]")
        data.set({"day": DAYS, "cost": [70, 80, 90]})
        app.wait_for("90")
        assert not app.shows("No data")
        data.set(SALES)
        app.wait_for("2,500")  # the choice still stands
        assert not app.shows("80")


def test_years_print_as_years():
    data = {"year": range(2010, 2025), "n": range(15)}
    with chart(lambda: nsh.line_chart(data, x="year", test_id="c")) as app:
        app.hover("id:c-plot")
        assert app.shows("2010") and app.shows("2017")


def test_a_long_line_of_names_is_drawn_to_scale():
    # Half of it is a slope and half is noise: thinning keeps more of the noise.
    n = 20_000
    data = {
        "name": [f"n{i}" for i in range(n)],
        "v": [i if i < n / 2 else (i * 7919) % n for i in range(n)],
    }
    with chart(lambda: nsh.line_chart(data, test_id="c")) as app:
        app.hover("id:c-plot")
        title = next(text for text in reversed(app.texts()) if text.startswith("n"))
        assert abs(int(title[1:]) - n / 2) < n / 100


def test_x_format_and_y_range():
    with chart(
        lambda: nsh.line_chart(
            SALES, y="revenue", x_format=lambda day: f"day {day.day}", y_range=(0, 10_000)
        )
    ) as app:
        assert app.shows("day 1") and app.shows("10K")


def test_a_million_points_draw_like_a_few():
    array = pytest.importorskip("numpy").arange(1_000_000) % 1000
    with chart(lambda: nsh.line_chart({"n": array}, test_id="c")) as app:
        app.hover("id:c-plot")
        assert app.shows("1,000")
        assert app.shows("800K")


def test_a_mistake_raises_where_it_is_made():
    with pytest.raises(ValueError, match="nsh.line_chart: no column 'nope'"):
        nsh.line_chart(SALES, y="nope")
    with pytest.raises(ValueError, match="curve must be one of"):
        nsh.line_chart(SALES, curve="wavy")
    with pytest.raises(ValueError, match='unknown agg "median"; use sum'):
        nsh.line_chart(SALES, agg="median")


def test_a_mistake_in_data_that_changes_is_logged(caplog):
    data = nsh.signal(SALES)
    with chart(lambda: nsh.line_chart(data, y="revenue")) as app, caplog.at_level(logging.ERROR):
        data.set({"other": [1]})
        app.wait_for("No data")
        data.set(SALES)
        app.wait_for("Mar 1")
    (record,) = caplog.records  # once, not for everything that reads the data
    assert "no column 'revenue'" in str(record.exc_info[1])
