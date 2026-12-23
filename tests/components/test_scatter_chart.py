"""The scatter chart: a dot per row."""

import pytest

import nsh
from nsh.testing import open

CITIES = [
    {"city": "Oslo", "rain": 0, "sun": 0, "land": "NO", "people": 7},
    {"city": "Rome", "rain": 5, "sun": 5, "land": "IT", "people": 28},
    {"city": "Lima", "rain": 10, "sun": 10, "land": "PE", "people": 100},
]


def chart(element):
    return open(element, size=(600, 400), desktop=True)


def test_a_dot_says_what_it_is():
    with chart(
        lambda: nsh.scatter_chart(
            CITIES, x="rain", y="sun", by="land", size="people", name="city", test_id="c"
        )
    ) as app:
        assert app.texts()[:3] == ["NO", "IT", "PE"]
        app.hover("id:c-plot")
        shown = app.texts()
        at = shown.index("Rome")
        assert shown[at : at + 9] == [
            "Rome", "land", "IT", "rain", "5", "sun", "5", "people", "28",
        ]  # fmt: skip


def test_x_and_y_are_the_first_two_columns_of_numbers():
    with chart(lambda: nsh.scatter_chart(CITIES)) as app:
        assert app.texts()[0] == "sun" and app.texts()[-1] == "rain"


def test_on_press_has_the_row_in_the_data():
    pressed = []
    with chart(
        lambda: nsh.scatter_chart(CITIES, x="rain", y="sun", on_press=pressed.append, test_id="c")
    ) as app:
        app.hover("id:c-plot")
        app.press("id:c-plot")
    assert pressed == [1]


def test_a_row_of_no_group_has_no_dot():
    rows = [{**CITIES[0], "land": None}, CITIES[1], {**CITIES[2], "land": float("nan")}]
    pressed = []
    options = {"x": "rain", "y": "sun", "by": "land", "test_id": "c"}
    with chart(lambda: nsh.scatter_chart(rows, on_press=pressed.append, **options)) as app:
        app.hover("id:c-plot")
        app.press("id:c-plot")
    assert pressed == [1]
    with chart(lambda: nsh.scatter_chart(rows[:1], **options)) as app:
        assert app.shows("No data")


def test_a_cloud_is_thinned_and_still_knows_its_rows():
    np = pytest.importorskip("numpy")
    n = 100_000
    data = {"x": np.linspace(0, 10, n), "y": np.linspace(0, 10, n)}
    pressed = []
    with chart(lambda: nsh.scatter_chart(data, on_press=pressed.append, test_id="c")) as app:
        app.hover("id:c-plot")
        app.press("id:c-plot")
    assert abs(data["x"][pressed[0]] - 5) < 0.2


def test_it_follows_its_data():
    data = nsh.signal([])
    with chart(lambda: nsh.scatter_chart(data, x="rain", y="sun")) as app:
        assert app.texts() == ["", "No data", ""]
        data.set(CITIES)
        app.wait_for("rain")
        assert not app.shows("No data")


def test_it_needs_two_measures():
    with pytest.raises(ValueError, match="nsh.scatter_chart needs two columns of numbers"):
        nsh.scatter_chart({"a": [1, 2]})
