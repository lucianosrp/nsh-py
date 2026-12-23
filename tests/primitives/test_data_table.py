"""The data table: windows of rows, sorting, selection and following data."""

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

import pytest

import nsh
from nsh.testing import open

ROWS = [
    {"city": "Oslo", "temp": 4.5, "day": dt.datetime(2026, 1, 3)},
    {"city": "Rome", "temp": 18.25, "day": dt.datetime(2026, 1, 1)},
    {"city": "Lima", "temp": None, "day": dt.datetime(2026, 1, 2)},
]


def cells(app, columns):
    """The body's texts, a list per row (the titles come after the rows)."""
    texts = app.texts()[:-columns]
    return [texts[i : i + columns] for i in range(0, len(texts), columns)]


def cities(app):
    return [row[0] for row in cells(app, 3)]


def test_it_shows_titles_and_formatted_values():
    with open(lambda: nsh.data_table(ROWS, labels={"temp": "°C"})) as app:
        assert app.texts()[-3:] == ["city", "°C", "day"]
        assert cells(app, 3) == [
            ["Oslo", "4.50", "2026-01-03"],
            ["Rome", "18.25", "2026-01-01"],
            ["Lima", "—", "2026-01-02"],
        ]


def test_format_and_columns():
    table = nsh.data_table(ROWS, columns=["temp", "city"], format={"temp": "{:.0f}°"})
    with open(table) as app:
        assert cells(app, 2) == [["4°", "Oslo"], ["18°", "Rome"], ["—", "Lima"]]


def test_a_title_sorts_up_then_down_then_not():
    with open(lambda: nsh.data_table(ROWS)) as app:
        app.press("text:temp")
        assert cities(app) == ["Oslo", "Rome", "Lima"]  # a missing value is last
        app.press("text:temp")
        assert cities(app) == ["Rome", "Oslo", "Lima"]  # both ways
        app.press("text:temp")
        assert cities(app) == ["Oslo", "Rome", "Lima"]
        app.press("id:sort:city")  # the arrows do the same
        assert cities(app) == ["Lima", "Oslo", "Rome"]
        app.press("id:sort:city")
        assert cities(app) == ["Rome", "Oslo", "Lima"]


def test_sort_by_is_where_it_starts():
    with open(lambda: nsh.data_table(ROWS, sort_by="day", descending=True)) as app:
        assert cities(app) == ["Oslo", "Lima", "Rome"]


def test_titles_do_nothing_when_not_sortable():
    with open(lambda: nsh.data_table(ROWS, sortable=False)) as app:
        app.press("text:temp")
        assert cities(app) == ["Oslo", "Rome", "Lima"]


def test_selected_is_the_row_in_the_data_however_it_is_sorted():
    chosen = nsh.signal(None)
    calls = []
    with open(lambda: nsh.data_table(ROWS, selected=chosen, on_select=calls.append)) as app:
        app.press("Rome")
        assert chosen() == 1
        app.press("text:city")  # Lima, Oslo, Rome
        app.press("Lima")
        assert chosen() == 2
        assert calls == [1, 2]


def test_the_arrow_keys_move_the_selection():
    chosen = nsh.signal(None)
    with open(lambda: nsh.data_table(ROWS, selected=chosen), desktop=True) as app:
        app.press("Oslo")
        app.press_key("down")
        assert chosen() == 1


def test_a_key_names_the_row_instead_of_its_position():
    data = nsh.signal(ROWS)
    chosen = nsh.signal(None)
    table = nsh.data_table(data, columns=["temp"], key="city", selected=chosen)
    with open(table, desktop=True) as app:
        assert [row[0] for row in cells(app, 1)] == ["4.50", "18.25", "—"]
        app.press("18.25")
        assert chosen() == "Rome"
        data.set(ROWS[1:])  # Rome is the first row now
        while app.shows("4.50"):
            pass
        app.press_key("down")
        assert chosen() == "Lima"


def test_on_activate_is_a_double_press_or_enter():
    opened = []
    with open(lambda: nsh.data_table(ROWS, on_activate=opened.append), desktop=True) as app:
        app.press("Rome")
        assert opened == []
        app.press_key("enter")
        assert opened == [1]


def test_it_follows_its_data():
    rows = nsh.signal(ROWS)
    with open(lambda: nsh.data_table(rows)) as app:
        app.press("text:city")
        rows.set([*ROWS, {"city": "Bonn", "temp": 9, "day": None}])
        app.wait_for("Bonn")
        assert cities(app) == ["Bonn", "Lima", "Oslo", "Rome"]  # still sorted
        rows.set([])
        app.wait_for("No rows")


def test_it_follows_new_columns():
    rows = nsh.signal([{"a": 1}])
    with open(lambda: nsh.data_table(rows, sort_by=None)) as app:
        app.press("text:a")
        rows.set([{"b": "x", "c": 2}])
        app.wait_for("text:x")
        assert app.texts() == ["x", "2", "b", "c"]


def test_the_titles_stay_when_a_filter_leaves_nothing():
    rows = nsh.signal(ROWS)
    options = {"labels": {"temp": "°C"}, "sort_by": "city", "selected": nsh.signal(0)}
    with open(lambda: nsh.data_table(rows, **options)) as app:
        rows.set([])
        app.wait_for("No rows")
        assert set(app.texts()) == {"No rows", "city", "°C", "day"}
        rows.set(ROWS[:1])
        app.wait_for("Oslo")
    with open(lambda: nsh.data_table([], columns=["a", "b"], labels={"a": "A"})) as app:
        assert set(app.texts()) == {"No rows", "A", "b"}
    with open(lambda: nsh.data_table([], labels={"a": "A"}, key="id")) as app:
        assert app.texts() == ["No rows"]


def test_a_mistake_in_data_that_changes_is_logged_once(caplog):
    rows = nsh.signal(ROWS)
    with open(lambda: nsh.data_table(rows, columns=["city", "temp"])) as app:
        rows.set([{"town": "Bonn"}])
        app.wait_for("No rows")
        rows.set(ROWS)
        app.wait_for("Oslo")
    (record,) = caplog.records
    assert "no column 'city' (columns: ['town'])" in str(record.exc_info[1])


def test_only_a_window_of_a_long_table_is_read():
    read = 0

    def show(value):
        nonlocal read
        read += 1
        return f"#{value}"

    data = {"n": range(100_000)}
    with open(lambda: nsh.data_table(data, format=show, test_id="t")) as app:
        assert app.shows("#0") and not app.shows("#200")
        assert read < 400
        app.scroll("id:t", 32 * 300)
        assert app.shows("#300")
        assert read < 4_000  # the way there, not the table


def test_sorting_a_long_table():
    data = {"n": [(i * 7919) % 100_000 for i in range(100_000)]}
    chosen = nsh.signal(None)
    with open(lambda: nsh.data_table(data, selected=chosen, sort_by="n")) as app:
        assert app.texts()[:3] == ["0", "1", "2"]
        app.press("text:2")
        assert data["n"][chosen()] == 2


def test_a_long_table_that_gets_short_shows_its_rows():
    data = nsh.signal({"n": range(5_000)})
    with open(lambda: nsh.data_table(data, test_id="t")) as app:
        app.scroll("id:t", 32 * 500)
        data.set({"n": range(20)})
        app.wait_for("19")
        data.set({"n": range(5)})
        app.wait_for("text:0")
        assert app.texts()[:5] == ["0", "1", "2", "3", "4"]


def test_a_search_cleared_shows_the_rows_in_view_again():
    whole, found = {"n": range(20_000)}, {"n": range(30_000, 30_500)}
    data = nsh.signal(whole)
    with open(lambda: nsh.data_table(data, selected=nsh.signal(None)), desktop=True) as app:
        app.press("text:0")
        app.press_key("end")
        app.wait_for("text:19999")
        data.set(found)
        app.wait_for("text:30499")
        data.set(whole)
        app.wait_for("text:495")  # where it was, not blank


def test_cell_class_sees_the_values_in_view():
    seen = []

    def colour(value):
        seen.append(value)
        return "text-rose-600" if value > 10 else None

    with open(lambda: nsh.data_table({"n": [5, None, 50]}, cell_class={"n": colour})):
        assert seen == [5, 50]


def test_a_value_a_format_did_not_expect_costs_its_own_cell(caplog):
    options = {"format": "{:.1f}", "cell_class": {"n": lambda v: "text-rose-600" if v > 1 else ""}}
    with open(lambda: nsh.data_table({"n": [1.25, "x", None]}, **options)) as app:
        assert app.texts() == ["1.2", "x", "—", "n"]
    assert len(caplog.records) == 2  # one for the texts, one for the classes


def test_a_missing_date_is_a_dash():
    pd = pytest.importorskip("pandas")
    df = pd.DataFrame({"day": pd.to_datetime(["2026-01-02", None])})
    with open(lambda: nsh.data_table(df)) as app:
        assert app.texts() == ["2026-01-02", "—", "day"]


@dataclass
class Trade:
    symbol: str
    price: float


@pytest.mark.parametrize("library", ["pandas", "polars", "numpy", "dataclasses"])
def test_any_table_of_data(library):
    if library == "dataclasses":
        data = [Trade("NVDA", 131.25), Trade("AAPL", 229.5)]
    elif library == "numpy":
        np = pytest.importorskip("numpy")
        data = {"symbol": ["NVDA", "AAPL"], "price": np.array([131.25, 229.5])}
    else:
        data = pytest.importorskip(library).DataFrame(
            {"symbol": ["NVDA", "AAPL"], "price": [131.25, 229.5]}
        )
    chosen = nsh.signal(None)
    with open(lambda: nsh.data_table(data, selected=chosen)) as app:
        app.press("text:symbol")
        assert cells(app, 2) == [["AAPL", "229.50"], ["NVDA", "131.25"]]
        app.press("AAPL")
        assert chosen() == 1


def test_a_pandas_index_comes_first():
    pd = pytest.importorskip("pandas")
    df = pd.DataFrame({"n": [1, 2]}, index=pd.Index(["x", "y"], name="id"))
    with open(lambda: nsh.data_table(df)) as app:
        assert set(app.texts()) == {"x", "1", "y", "2", "id", "n"}


def test_columns_of_the_same_name():
    pd = pytest.importorskip("pandas")
    df = pd.DataFrame([[1, 2]], columns=["a", "a"])
    with open(lambda: nsh.data_table(df)) as app:
        assert app.texts() == ["1", "2", "a", "a"]


def test_columns_of_the_same_name_sort_by_themselves():
    pd = pytest.importorskip("pandas")
    df = pd.DataFrame([[1, 9], [2, 7], [3, 8]], columns=["a", "a"])
    with open(lambda: nsh.data_table(df)) as app:
        app.press("id:sort:a#2")
        assert cells(app, 2) == [["2", "7"], ["3", "8"], ["1", "9"]]
        app.press("id:sort:a#2")
        assert cells(app, 2) == [["1", "9"], ["3", "8"], ["2", "7"]]


def test_what_a_filter_leaves_of_a_pandas_index_is_not_shown():
    pd = pytest.importorskip("pandas")
    df = pd.DataFrame({"n": [1, 2, 3]})
    with open(lambda: nsh.data_table(df[df["n"] > 1])) as app:
        assert app.texts() == ["2", "3", "n"]
    with open(lambda: nsh.data_table(df[df["n"] > 1], index=True)) as app:
        assert set(app.texts()) == {"1", "2", "3", "", "n"}


def test_a_key_among_columns_the_table_names():
    chosen = nsh.signal(None)
    rows = [(7, "Oslo"), (8, "Rome")]
    table = nsh.data_table(rows, columns=["id", "city"], key="id", selected=chosen)
    with open(table) as app:
        app.press("Rome")
        assert chosen() == 8


@pytest.mark.parametrize(
    "options",
    [
        {"columns": ["nope"]},
        {"format": {"nope": "{}"}},
        {"widths": {"nope": 80}},
        {"labels": {"nope": "Nope"}},
        {"pinned": ["nope"]},
        {"sort_by": "nope"},
        {"key": "nope"},
    ],
)
def test_an_unknown_column_is_an_error_that_lists_them(options):
    with pytest.raises(ValueError, match=r"no column 'nope' \(columns: \['city', 'temp', 'day'\]"):
        nsh.data_table(ROWS, **options)


def test_a_missing_decimal_sorts_last():
    data = [{"a": Decimal("NaN")}, {"a": Decimal(2)}, {"a": Decimal(1)}]
    with open(lambda: nsh.data_table(data, sort_by="a")) as app:
        assert [t for t in app.texts() if t != "a"] == ["1", "2", "—"]


def test_a_column_that_does_not_compare_sorts_by_its_text():
    numpy = pytest.importorskip("numpy")
    data = {"a": [numpy.array([2, 0]), numpy.array([1, 5])]}
    with open(lambda: nsh.data_table(data, sort_by="a")) as app:
        assert [t for t in app.texts() if t != "a"] == ["[1 5]", "[2 0]"]


def test_sort_by_finds_a_column_by_its_name():
    with open(lambda: nsh.data_table({"0": [3, 1, 2]}, sort_by=0)) as app:
        assert [t for t in app.texts() if t != "0"] == ["1", "2", "3"]
