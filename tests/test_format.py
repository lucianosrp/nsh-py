"""How numbers print on axes, in tooltips and in metrics."""

from decimal import Decimal

import pytest

from nsh._format import along_axis, formatter, grouped, number_formatter, place, show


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
        ([0, 1e-10, 2e-10], ["0", "1e-10", "2e-10"]),
        ([], []),
    ],
)
def test_along_axis(ticks, texts):
    assert along_axis(ticks) == texts


def test_a_format_for_ints_works_on_a_chart():
    assert number_formatter("{:,d}")(1234.0) == "1,234"
    assert [number_formatter(None)(v) for v in (2.0, 2.5)] == ["2", "2.5"]


def test_a_year_is_a_place_not_an_amount():
    assert along_axis([2010, 2020], places=True) == ["2010", "2020"]
    assert [place(v) for v in (2024.0, 12480, -1999.5)] == ["2024", "12,480", "-1999.5"]


def test_whole_numbers_of_any_size_are_exact():
    assert grouped(2**53 + 1) == "9,007,199,254,740,993"
    assert grouped(10**400).startswith("10,000,")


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


def test_decimals_are_numbers():
    assert [grouped(Decimal(v)) for v in ("1234.5", "1000", "0.00012", "Infinity")] == [
        "1,234.5",
        "1,000",
        "0.00012",
        "Infinity",
    ]
    assert grouped(Decimal("12345678901234567.25")) == "12,345,678,901,234,567.25"  # exact
    assert show(Decimal("NaN"), grouped) == "—"
