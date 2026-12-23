"""The bar chart: groups, stacks, bars lying down."""

import datetime as dt

import nsh
from nsh.testing import open

ORDERS = [
    {"product": "Widget", "region": "North", "sold": 3},
    {"product": "Gadget", "region": "North", "sold": 5},
    {"product": "Widget", "region": "South", "sold": 4},
    {"product": "Gizmo", "region": "South", "sold": 1},
]


def chart(element):
    return open(element, size=(600, 400), desktop=True)


def test_rows_of_a_name_add_up_in_the_order_they_come():
    with chart(lambda: nsh.bar_chart(ORDERS, x="product", test_id="c")) as app:
        assert [t for t in app.texts() if t.isalpha()] == ["Widget", "Gadget", "Gizmo"]
        app.hover("id:c-plot")
        assert app.texts()[-3:] == ["Gadget", "sold", "5"]
        assert app.shows("7") and app.shows("0")  # the axis, from 0


def test_a_dict_is_a_chart():
    with chart(lambda: nsh.bar_chart({"Oslo": 12, "Rome": 30}, show_values=True)) as app:
        assert {"Oslo", "Rome", "12", "30"} <= set(app.texts())


def test_side_by_side_or_stacked():
    with chart(lambda: nsh.bar_chart(ORDERS, x="product", by="region")) as app:
        assert app.texts()[:2] == ["North", "South"]
        assert not app.shows("8")
    with chart(lambda: nsh.bar_chart(ORDERS, x="product", by="region", stacked=True)) as app:
        assert app.shows("8")


def test_counting_rows_lying_down():
    with chart(
        lambda: nsh.bar_chart(ORDERS, x="product", agg="count", horizontal=True, test_id="c")
    ) as app:
        app.hover("id:c-plot")
        assert app.texts()[-3:] == ["Gadget", "count", "1"]


def test_long_names_are_cut_to_fit():
    names = {f"{letter} product with a very long name": 1 for letter in "ABCDEFGH"}
    with chart(lambda: nsh.bar_chart(names)) as app:
        cut = [text for text in app.texts() if text.endswith("…")]
        assert [text[0] for text in cut] == list("ABCDEFGH")


def test_names_that_would_be_cut_to_the_same_are_left_out_instead():
    names = {f"2026-{month:02}-01": month for month in range(1, 13)}
    with chart(lambda: nsh.bar_chart(names)) as app:
        shown = [text for text in app.texts() if text.startswith("2026")]
        assert shown[0] == "2026-01-01"
        assert 2 <= len(shown) < 12
        assert not any(text.endswith("…") for text in shown)


def test_many_dates_show_some_of_them():
    days = [dt.date(2026, 1, 1) + dt.timedelta(days=i) for i in range(60)]
    with chart(lambda: nsh.bar_chart({"day": days, "n": range(60)})) as app:
        shown = [text for text in app.texts() if text[:3] in ("Jan", "Feb", "Mar")]
        assert shown[0] == "Jan 1"
        assert 4 <= len(shown) <= 15


def test_on_press_has_the_name():
    pressed = []
    with chart(
        lambda: nsh.bar_chart(ORDERS, x="product", on_press=pressed.append, test_id="c")
    ) as app:
        app.hover("id:c-plot")
        app.press("id:c-plot")
    assert pressed == ["Gadget"]


def test_bars_of_loss_go_down():
    with chart(lambda: nsh.bar_chart({"a": -5, "b": 5})) as app:
        assert app.shows("-4") and app.shows("4")


def test_a_pile_of_gains_and_losses_goes_both_ways():
    data = {"quarter": ["Q1"], "in": [6], "out": [-4]}
    with chart(lambda: nsh.bar_chart(data, stacked=True, show_values=True, test_id="c")) as app:
        assert {"-4", "6"} <= set(app.texts())
        app.hover("id:c-plot")
        assert app.texts()[-2:] == ["Total", "2"]


def test_year_ends_are_told_apart():
    days = [dt.date(year, 12, 31) for year in range(2021, 2025)]
    with chart(lambda: nsh.bar_chart({"day": days, "n": [1, 2, 3, 4]})) as app:
        assert app.shows("Dec 31, 2021") and app.shows("Dec 31, 2024")
