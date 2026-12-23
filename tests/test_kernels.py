"""The number crunching behind charts (src/kernels.rs)."""

import math
from array import array

import pytest

from nsh import _core

NAN = float("nan")


def col(*values):
    return array("d", values).tobytes()


def nums(column):
    return [None if math.isnan(v) else v for v in array("d", column)]


def rows(column):
    return list(array("I", column))


def test_pivot_sorts_and_combines_rows_of_one_x():
    xs, (total,) = _core.pivot(col(3, 1, 3, NAN), [col(10, 1, 20, 99)], "sum")
    assert nums(xs) == [1, 3]
    assert nums(total) == [1, 30]


@pytest.mark.parametrize(
    ("agg", "expected"),
    [("sum", 6), ("mean", 3), ("min", 2), ("max", 4), ("count", 2)],
)
def test_pivot_aggs_skip_missing_values(agg, expected):
    _, (out,) = _core.pivot(col(0, 0, 0, 1), [col(2, 4, NAN, NAN)], agg)
    assert nums(out) == [expected, None]


def test_pivot_gives_each_group_a_column():
    xs, out = _core.pivot(col(1, 1, 2, 2), [col(5, 6, 7, 8)], "sum", by=col(0, 1, 1, NAN), groups=2)
    assert nums(xs) == [1, 2]
    assert [nums(c) for c in out] == [[5, None], [6, 7]]


def test_pivot_rejects_bad_input():
    with pytest.raises(ValueError, match="unknown agg"):
        _core.pivot(col(1), [col(1)], "median")
    with pytest.raises(ValueError, match="same length"):
        _core.pivot(col(1, 2), [col(1)], "sum")
    with pytest.raises(ValueError, match="float64"):
        _core.pivot(b"abc", [], "sum")


def test_stack_and_extent():
    assert [nums(c) for c in _core.stack([col(1, 2), col(NAN, 3)])] == [[1, 2], [1, 5]]
    assert _core.extent([col(3, NAN), col(-1, float("inf"))]) == (-1, 3, True)
    assert _core.extent([col(1, 2.5)]) == (1, 2.5, False)
    assert _core.extent([col(NAN)]) is None
    assert _core.extent([]) is None


def test_up_and_down_parts_gains_from_losses():
    ups, downs, back = _core.up_and_down([col(3, -1, NAN), col(2, 4, -5)])
    assert [nums(c) for c in ups] == [[3, None, None], [2, 4, None]]
    assert [nums(c) for c in downs] == [[None, -1, None], [None, None, -5]]
    assert nums(back) == [-5, -4, 0]
    assert _core.up_and_down([col(0, 1, NAN)]) is None


def test_decimate_keeps_every_peak():
    values = [math.sin(i / 500) for i in range(100_000)]
    values[54_321] = 50.0
    values[77_777] = -50.0
    kept = rows(_core.decimate([col(*values)], 500))
    assert len(kept) <= 500 * 4
    assert kept == sorted(set(kept))
    assert kept[0] == 0 and kept[-1] == 99_999
    assert {54_321, 77_777} <= set(kept)


def test_decimate_leaves_short_columns_alone():
    assert _core.decimate([col(*range(100))], 500) is None


def test_thin_keeps_one_point_of_each_group_per_place():
    n = 10_000
    x, y = col(*(i % 10 for i in range(n))), col(*(i % 5 for i in range(n)))
    group = col(*(i % 2 for i in range(n)))
    kept = rows(_core.thin(x, y, group, 1000))
    assert len(kept) == 10
    assert min(kept) >= n - 10  # the last ones, drawn on top
    assert _core.thin(x, y, group, n) is None


def test_thin_leaves_out_what_has_no_place():
    x, y, group = col(1, NAN, 3, 4), col(1, 2, math.inf, 4), col(0, 0, 0, NAN)
    assert rows(_core.thin(x, y, group, 100)) == [0]


def test_thin_keeps_to_its_limit_and_what_stands_alone():
    n = 40_000
    x = [(i * 7919 % n) / n for i in range(n)] + [50.0, NAN]
    y = [(i * 104729 % n) / n for i in range(n)] + [50.0, 1.0]
    kept = rows(_core.thin(col(*x), col(*y), col(*[0.0] * (n + 2)), 1000))
    assert n in kept and n + 1 not in kept
    assert len(kept) <= 1000

    x[-2] = y[-2] = 0.5
    kept = rows(_core.thin(col(*x), col(*y), col(*[0.0] * (n + 2)), 1000))
    assert 500 < len(kept) <= 1000


def test_gather():
    (out,) = _core.gather([col(1, 2, 3)], array("I", [2, 0]).tobytes())
    assert nums(out) == [3, 1]
