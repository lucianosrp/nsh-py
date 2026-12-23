"""What charts share: round ticks, dates, colours and series."""

import datetime as dt
from decimal import Decimal
from itertools import pairwise

import pytest

from nsh._charts import ticks
from nsh._charts.colors import PALETTE, Palette
from nsh._charts.layout import names_along, value_axis
from nsh._charts.series import frame_of, tabulate
from nsh._data import seconds


def at(*moment):
    return seconds(dt.datetime(*moment))


@pytest.mark.parametrize(
    ("low", "high", "count", "expected"),
    [
        (0, 100, 5, [0, 20, 40, 60, 80, 100]),
        (0, 84_000, 4, [0, 20_000, 40_000, 60_000, 80_000]),
        (0, 0.3, 3, [0, 0.1, 0.2, 0.3]),  # not 0.30000000000000004
        (-5, 5, 2, [-5, 0, 5]),
        (3, 3, 5, [3]),
    ],
)
def test_numbers(low, high, count, expected):
    assert ticks.numbers(low, high, count) == expected


def test_whole_numbers_have_no_ticks_between_them():
    assert ticks.numbers(0, 3, 8) == [0, 0.5, 1, 1.5, 2, 2.5, 3]
    assert ticks.numbers(0, 3, 8, whole=True) == [0, 1, 2, 3]
    assert ticks.numbers(0.2, 0.8, 3, whole=True) == [0.2, 0.4, 0.6, 0.8]  # but for these
    assert ticks.nice(0, 3, 8, whole=True) == (0, 3)


def test_nice_moves_out_to_round_numbers():
    assert ticks.nice(3, 97, 5) == (0, 100)
    assert ticks.nice(-3, 7.2, 5) == (-4, 8)
    low, high = ticks.nice(5, 5, 5)  # one value: room around it
    assert low < 5 < high


@pytest.mark.parametrize(
    ("low", "high", "count", "expected"),
    [
        (at(2024, 6, 1), at(2027, 6, 1), 3, ["2025", "2026", "2027"]),
        (at(2025, 11, 5), at(2026, 3, 5), 4, ["Dec", "2026", "Feb", "Mar"]),
        (at(2026, 3, 2), at(2026, 3, 16), 2, ["Mar 2", "Mar 9", "Mar 16"]),  # Mondays
        (at(2026, 3, 1, 22), at(2026, 3, 2, 2), 4, ["22:00", "23:00", "Mar 2", "01:00", "02:00"]),
        (at(2026, 3, 1, 9, 0), at(2026, 3, 1, 9, 1), 2, ["09:00:00", "09:00:30", "09:01:00"]),
    ],
)
def test_dates(low, high, count, expected):
    assert [text for _, text in ticks.dates(low, high, count)] == expected


def test_a_date_alone_says_as_much_as_the_others_need():
    days = [at(2026, 3, 1), at(2026, 3, 2)]
    months = [at(2026, 3, 1), at(2026, 4, 1)]
    times = [at(2026, 3, 1, 9), at(2026, 3, 1, 9, 30)]
    assert ticks.long_date(days)(days[0]) == "Mar 1, 2026"
    assert ticks.long_date(months)(months[0]) == "Mar 2026"
    assert ticks.long_date(times)(times[1]) == "Mar 1, 09:30"
    assert ticks.short_dates(days) == ["Mar 1", "Mar 2"]
    assert ticks.short_dates(months) == ["Mar 2026", "Apr"]
    assert ticks.short_dates(times) == ["09:00", "09:30"]


def test_dates_side_by_side_say_the_year_when_it_takes_one():
    ends = [at(2024, 12, 31), at(2025, 12, 31)]
    assert ticks.short_dates(ends) == ["Dec 31, 2024", "Dec 31, 2025"]
    quarters = [at(2025, 7, 1), at(2025, 10, 1), at(2026, 1, 1), at(2026, 4, 1)]
    assert ticks.short_dates(quarters) == ["Jul 2025", "Oct", "2026", "Apr"]
    assert ticks.short_dates([at(2025, 7, 1), at(2026, 7, 1)]) == ["Jul 2025", "Jul 2026"]


def test_a_series_keeps_its_colour_when_others_go():
    palette = Palette()
    assert palette.colors(["North", "South", "West"]) == list(PALETTE[:3])
    assert palette.colors(["West"]) == [PALETTE[2]]
    assert palette.colors(["East", "West"]) == [PALETTE[3], PALETTE[2]]


def test_no_two_on_screen_share_a_colour():
    palette = Palette()
    palette.colors("ABCDEFGH")
    (reused,) = palette.colors("I")
    for shown in ("AI", "IA", "ABCDEFGI"):
        colors = palette.colors(shown)
        assert len(set(colors)) == len(shown)
        assert colors[shown.index("I")] == reused  # it was there first


def test_colours_given():
    assert Palette("emerald-500").colors(["a"])[0].paint("fill") == "fill-emerald-500"
    assert Palette("#ff0000").colors(["a"])[0].paint("bg", 20) == "bg-[#ff0000]/20"
    first, second = Palette({"b": "#00ff00"}).colors(["a", "b"])
    assert first == PALETTE[0]
    assert second.light == "[#00ff00]"


def test_the_default_colours_differ_in_the_dark():
    assert PALETTE[0].paint("stroke") == "stroke-[#257de0] dark:stroke-[#338ced]"


ROWS = [
    {"day": "Mon", "shop": "A", "sales": 1, "cost": 10},
    {"day": "Mon", "shop": "B", "sales": 2, "cost": 20},
    {"day": "Tue", "shop": "A", "sales": 3, "cost": 30},
]


def table(data=ROWS, **options):
    given = {"x": None, "y": None, "by": None, "agg": "sum", "labels": None, **options}
    made = tabulate(frame_of(data, "nsh.line_chart"), palette=Palette(), **given)
    return made, {s.title: list(memoryview(s.values).cast("d")) for s in made.series}


def test_every_column_of_numbers_by_the_first_that_is_not():
    made, series = table()
    assert list(made.names) == ["Mon", "Tue"]
    assert series == {"sales": [3, 3], "cost": [30, 30]}


def test_by_makes_a_series_per_value():
    _, series = table(x="day", y="sales", by="shop")
    assert series["A"] == [1, 3]
    assert series["B"][0] == 2 and series["B"][1] != series["B"][1]  # none on Tuesday


def test_count_needs_no_column():
    assert table(x="day", agg="count")[1] == {"count": [2, 1]}


def test_plain_numbers_go_by_their_place():
    made, series = table([5, 7, 6])
    assert (made.kind, list(memoryview(made.x).cast("d"))) == ("number", [0, 1, 2])
    assert series == {"value": [5, 7, 6]}


def test_a_dict_of_numbers_is_names_and_values():
    made, series = table({"Oslo": 12, "Rome": 30})
    assert list(made.names) == ["Oslo", "Rome"]
    assert series == {"value": [12, 30]}


def test_a_pandas_index_is_the_default_x():
    pd = pytest.importorskip("pandas")
    df = pd.DataFrame({"n": [1, 2]}, index=pd.date_range("2026-01-01", periods=2))
    made, _ = table(df)
    assert made.kind == "time"
    assert list(memoryview(made.x).cast("d")) == [at(2026, 1, 1), at(2026, 1, 2)]


def test_what_a_filter_leaves_of_a_pandas_index_is_no_x():
    pd = pytest.importorskip("pandas")
    df = pd.DataFrame({"shop": ["A", "B", "C"], "n": [1, 2, 3]})
    made, _ = table(df[df["n"] > 1])
    assert list(made.names) == ["B", "C"]
    # With nothing better, it is: years, perhaps.
    made, _ = table(pd.Series([5, 6], index=[2024, 2025]))
    assert list(memoryview(made.x).cast("d")) == [2024, 2025]


@pytest.mark.parametrize("other", [None, float("nan"), Decimal("30.5")])
def test_a_dict_of_numbers_may_have_missing_and_exact_ones(other):
    made, _ = table({"Oslo": 12, "Rome": other})
    assert list(made.names) == ["Oslo", "Rome"]


def test_x_comes_back_as_the_data_has_it():
    pd = pytest.importorskip("pandas")
    days = pd.date_range("2026-01-01", periods=3, tz="Europe/Paris")
    made, _ = table(pd.DataFrame({"day": days, "n": [1, 2, 3]}))
    assert made.value(memoryview(made.x).cast("d")[1]) == days[1]
    days = [dt.date(2026, 1, 1), dt.date(2026, 1, 2)]
    made, _ = table({"day": days, "n": [1, 2]})
    assert made.value(seconds(days[1])) == days[1]
    assert type(made.value(seconds(days[1]))) is dt.date


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"y": "shop"}, "nsh.line_chart: column 'shop' holds text, not numbers"),
        ({"x": "nope"}, "nsh.line_chart: no column 'nope'"),
        ({"by": "shop"}, r"splits one column into series; name it as y \(there are \['sales'"),
        ({"data": [{"a": "x"}]}, "there is no column of numbers to draw"),
        (
            {"data": {"k": list(range(9)), "n": list(range(9))}, "y": "n", "by": "k"},
            "makes 9 series, and more than 8 can't be told apart",
        ),
    ],
)
def test_mistakes_say_what_to_do(options, message):
    with pytest.raises(ValueError, match=message):
        table(**options)


def test_names_along_the_bottom():
    whole = ["Chairs", "Desks", "Lamps"]
    assert names_along(whole, [50, 150, 250], 300) == list(enumerate(whole))

    regions = ["North America", "South America", "East Asia"]
    short = names_along(regions, [30, 90, 150], 180)
    assert [row for row, _ in short] == [0, 1, 2]
    assert [text[0] for _, text in short] == ["N", "S", "E"]
    assert all(text.endswith("…") for _, text in short)

    days = [f"2026-01-{day:02}" for day in range(1, 11)]
    found = names_along(days, [day * 44.0 for day in range(10)], 400)
    assert found[0] == (0, "2026-01-01")
    assert all(text == days[row] for row, text in found)
    assert len({after - row for (row, _), (after, _) in pairwise(found)}) == 1  # every nth


def test_one_name_wider_than_the_chart_is_cut():
    assert names_along(["A name " * 20] * 2, [25, 75], 100)[0][1].endswith("…")


def test_values_along_the_bottom_never_touch():
    extent = (0.0, 550_000.0, True)
    wide = value_axis(extent, 800, "${:,.0f}", upright=False)
    narrow = value_axis(extent, 200, "${:,.0f}", upright=False)
    assert 1 < len(narrow.ticks) < len(wide.ticks)
    assert narrow.ticks[0] == (0, "$0")
