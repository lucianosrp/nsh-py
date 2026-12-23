"""Reading tabular data: every shape gives the same columns."""

import dataclasses
import datetime as dt
import math
from array import array
from collections import namedtuple
from decimal import Decimal

import pytest

from nsh import _data

pd = pytest.importorskip("pandas")
pl = pytest.importorskip("polars")
np = pytest.importorskip("numpy")

DAY = 86400.0
WHEN = [dt.datetime(2026, 1, 2), dt.datetime(2026, 1, 1, 12), None]
COLUMNS = {
    "city": ["Rome", "Oslo", None],
    "temp": [18.5, None, 4.0],
    "n": [3, 1, 2],
    "ok": [True, False, True],
    "when": WHEN,
}
Row = namedtuple("Row", COLUMNS)


@dataclasses.dataclass
class Record:
    city: str
    temp: float
    n: int
    ok: bool
    when: dt.datetime


ROWS = list(zip(*COLUMNS.values(), strict=True))
SHAPES = {
    "dict": COLUMNS,
    "records": [dict(zip(COLUMNS, row, strict=True)) for row in ROWS],
    "namedtuples": [Row(*row) for row in ROWS],
    "dataclasses": [Record(*row) for row in ROWS],
    "pandas": pd.DataFrame(COLUMNS),
    "polars": pl.DataFrame(COLUMNS),
    "arrays": {
        "city": np.array(COLUMNS["city"], dtype=object),
        "temp": np.array([18.5, np.nan, 4.0]),
        "n": np.array([3, 1, 2]),
        "ok": np.array([True, False, True]),
        "when": np.array(WHEN, dtype="datetime64[ns]"),
    },
}


@pytest.fixture(params=SHAPES, ids=str)
def frame(request):
    return _data.read(SHAPES[request.param])


def floats(column):
    return [None if math.isnan(v) else v for v in array("d", column.floats())]


def test_kinds(frame):
    assert len(frame) == 3
    assert {c.name: c.kind for c in frame.columns} == {
        "city": "text",
        "temp": "number",
        "n": "number",
        "ok": "bool",
        "when": "time",
    }


def test_floats(frame):
    assert floats(frame.column("temp")) == [18.5, None, 4.0]
    assert floats(frame.column("n")) == [3, 1, 2]
    assert floats(frame.column("ok")) == [1, 0, 1]
    first = (dt.date(2026, 1, 1) - dt.date(1970, 1, 1)).days * DAY
    assert floats(frame.column("when")) == [first + DAY, first + DAY / 2, None]
    with pytest.raises(TypeError, match="'city' holds text"):
        frame.column("city").floats()


def test_take(frame):
    assert frame.column("n").take(slice(0, 2)) == [3, 1]
    assert frame.column("n").take([2, 0]) == [2, 3]
    assert frame.column("when").take(slice(0, 1)) == [WHEN[0]]


def test_order_keeps_missing_values_last(frame):
    def order(name, descending=False):
        return [int(row) for row in frame.column(name).order(descending)]

    assert order("n") == [1, 2, 0]
    assert order("n", descending=True) == [0, 2, 1]
    assert order("temp") == [2, 0, 1]
    assert order("temp", descending=True) == [0, 2, 1]
    assert order("city") == [1, 0, 2]
    assert order("city", descending=True) == [0, 1, 2]
    assert order("when") == [1, 0, 2]
    assert order("when", descending=True) == [0, 1, 2]


def test_order_feeds_take(frame):
    order = frame.column("n").order()
    assert frame.column("n").take(order[0:2]) == [1, 2]


def test_groups(frame):
    codes, groups = frame.column("city").groups()
    assert groups == ["Rome", "Oslo"]
    assert [None if math.isnan(c) else c for c in array("d", codes)] == [0, 1, None]


@pytest.mark.parametrize("descending", [False, True])
@pytest.mark.parametrize("make", [dict, pd.DataFrame, pl.DataFrame], ids=["dict", "pd", "pl"])
def test_order_is_stable(make, descending):
    frame = _data.read(make({"k": [1, 0, 1, 0, 1]}))
    ones, zeros = [0, 2, 4], [1, 3]
    expected = ones + zeros if descending else zeros + ones
    assert [int(r) for r in frame.column("k").order(descending)] == expected


def test_a_categorical_keeps_its_own_order():
    sizes = pd.Categorical(["L", "S", None, "S"], categories=["S", "M", "L"])
    codes, groups = _data.read(pd.DataFrame({"size": sizes})).column("size").groups()
    assert groups == ["S", "L"]
    assert [None if math.isnan(c) else c for c in array("d", codes)] == [1, 0, None, 0]


def test_pandas_nullable_and_zoned_columns():
    frame = _data.read(
        pd.DataFrame(
            {
                "n": pd.array([1, None], dtype="Int64"),
                "when": pd.to_datetime(["2026-01-01 09:00", None]).tz_localize("Asia/Tokyo"),
            }
        )
    )
    assert floats(frame.column("n")) == [1, None]
    # By its own clock: nine o'clock in Tokyo is drawn at nine o'clock.
    assert floats(frame.column("when"))[0] % DAY == 9 * 3600


def test_polars_dates_and_zones():
    frame = _data.read(
        pl.DataFrame({"d": [dt.date(1970, 1, 3), None]}).with_columns(
            z=pl.lit(dt.datetime(2026, 1, 1))
            .dt.replace_time_zone("UTC")
            .dt.convert_time_zone("Asia/Tokyo")
        )
    )
    assert floats(frame.column("d")) == [2 * DAY, None]
    assert floats(frame.column("z"))[0] % DAY == 9 * 3600


def test_a_series_is_one_column():
    assert _data.read(pd.Series([1, 2], name="n")).labels == ["n"]
    assert _data.read(pd.Series([1, 2])).labels == ["value"]
    assert _data.read(pl.Series("n", [1, 2])).labels == ["n"]


def test_plain_values_and_arrays():
    assert _data.read([3, 1, 2]).column("value").take(slice(None)) == [3, 1, 2]
    assert _data.read(["a", "b"]).column("value").kind == "text"
    assert _data.read(np.arange(3)).column("value").kind == "number"
    grid = _data.read(np.array([[1, 2], [3, 4]]), columns=["a", "b"])
    assert grid.column("b").take(slice(None)) == [2, 4]


def test_mixed_and_exact_numbers():
    frame = _data.read({"mixed": [2, "10", 1], "money": [Decimal("1.5"), None, Decimal(2)]})
    assert frame.column("mixed").kind == "text"
    assert list(frame.column("mixed").order()) == [2, 1, 0]  # they don't compare: by text
    assert frame.column("money").kind == "number"
    assert floats(frame.column("money")) == [1.5, None, 2]


def test_records_are_read_as_they_are_needed():
    class Watched(dict):
        reads = 0

        def get(self, key, default=None):
            Watched.reads += 1
            return super().get(key, default)

    frame = _data.read([Watched(n=i) for i in range(1000)])
    assert frame.column("n").take(slice(10, 12)) == [10, 11]
    assert Watched.reads == 2


def test_duplicate_pandas_labels():
    frame = _data.read(pd.DataFrame([[1, 2]], columns=["a", "a"]))
    assert [c.take(slice(None)) for c in frame.columns] == [[1], [2]]


def test_moment_undoes_seconds():
    when = dt.datetime(1965, 3, 4, 5, 6, 7)
    assert _data.moment(_data.seconds(when)) == when
