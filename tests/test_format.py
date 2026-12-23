"""How numbers print on axes, in tooltips and in metrics."""

import pytest

from nsh._format import along_axis, formatter, grouped, show


@pytest.mark.parametrize(
    ("ticks", "texts"),
    [
        ([0, 1000, 2000], ["0", "1,000", "2,000"]),
        ([0, 5000, 10000], ["0", "5K", "10K"]),  # one unit along an axis
        ([0, 500_000, 1_000_000], ["0", "0.5M", "1.0M"]),
        ([-0.25, 0.0, 0.25], ["-0.25", "0", "0.25"]),
        ([10, 12.5, 15], ["10.0", "12.5", "15.0"]),
        ([2e9, 3e9], ["2B", "3B"]),
        ([5], ["5"]),
        ([], []),
    ],
)
def test_along_axis(ticks, texts):
    assert along_axis(ticks) == texts


def test_grouped():
    assert [grouped(v) for v in (12480, 3.5, 0.00012, 1234.567, True, "x")] == [
        "12,480",
        "3.5",
        "0.00012",
        "1,234.57",
        "True",
        "x",
    ]


def test_formatter_and_missing():
    assert formatter("${:,.0f}")(1234.5) == "$1,234"
    assert formatter(lambda v: v + 1)(1) == "2"
    assert show(None, formatter("{:.1f}")) == "—"
