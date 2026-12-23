"""The pie chart: shares of a whole."""

import nsh
from nsh.testing import open

COSTS = {"Rent": 50, "Food": 100, "Fun": 50}


def chart(element):
    return open(element, size=(600, 400), desktop=True)


def test_a_slice_says_its_share():
    with chart(lambda: nsh.pie_chart(COSTS, test_id="c")) as app:
        assert app.texts() == ["Rent", "Food", "Fun"]
        app.hover("id:c-plot")
        assert app.texts()[-5:] == ["Food", "Value", "100", "Share", "50.0%"]


def test_a_donut_has_the_total_in_it():
    with chart(lambda: nsh.pie_chart(COSTS, donut=True, format="€{:.0f}")) as app:
        assert app.shows("€200") and app.shows("Total")
        app.press("role:button[Food]")  # leaving one out
        assert app.shows("€100")
    with chart(lambda: nsh.pie_chart(COSTS, donut=True, center="Mine")) as app:
        assert app.shows("Mine") and not app.shows("Total")


def test_the_smallest_of_many_go_together():
    many = {f"n{i}": i + 1 for i in range(12)}
    with chart(lambda: nsh.pie_chart(many)) as app:
        assert app.texts() == [f"n{i}" for i in range(5, 12)] + ["Other"]


def test_rows_of_a_name_add_up_and_nothing_has_no_slice():
    data = [
        {"kind": "a", "n": 1},
        {"kind": "b", "n": 0},
        {"kind": "a", "n": 2},
    ]
    with chart(lambda: nsh.pie_chart(data, donut=True, legend=True)) as app:
        assert app.texts()[0] == "a" and not app.shows("b")
        assert app.shows("3")


def test_on_press_has_the_name():
    pressed = []
    with chart(lambda: nsh.pie_chart(COSTS, on_press=pressed.append, test_id="c")) as app:
        app.hover("id:c-plot")
        app.press("id:c-plot")
    assert pressed == ["Food"]


def test_leaving_out_a_slice_and_filtering_out_the_others_leaves_it():
    data = nsh.signal(COSTS)
    with chart(lambda: nsh.pie_chart(data, donut=True, legend=True)) as app:
        app.press("role:button[Rent]")
        assert app.shows("150")
        data.set({"Rent": 50})
        app.wait_for("text:50")
        assert not app.shows("No data")


def test_nothing_to_show():
    with chart(lambda: nsh.pie_chart({"a": 0})) as app:
        assert app.shows("No data")
