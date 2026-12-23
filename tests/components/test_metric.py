"""The metric: a value, how it changed, and a small line."""

from decimal import Decimal

import pytest

import nsh
from nsh.components.metric import BAD_CLASS, GOOD_CLASS, SAME_CLASS, _change
from nsh.testing import open


def test_values_print_grouped_or_as_told():
    with open(lambda: nsh.metric("Visitors", 12480)) as app:
        assert app.texts() == ["Visitors", "12,480"]
    with open(lambda: nsh.metric("Revenue", 48250.4, format="${:,.0f}")) as app:
        assert app.shows("$48,250")
    with open(lambda: nsh.metric("Uptime", "99.98%")) as app:
        assert app.shows("99.98%")
    with open(lambda: nsh.metric("Mean", None)) as app:
        assert app.shows("—")


def test_the_change_and_its_caption():
    with open(
        lambda: nsh.metric("A", 1, delta=0.123, delta_format="{:.0%}", caption="vs last week")
    ) as app:
        assert app.texts()[2:] == ["▲ 12%", "vs last week"]
    with open(lambda: nsh.metric("A", 1, delta=-3)) as app:
        assert app.shows("▼ 3")


@pytest.mark.parametrize(
    ("delta", "better", "text", "class_"),
    [
        (2, "up", "▲ 2", GOOD_CLASS),
        (2, "down", "▲ 2", BAD_CLASS),
        (-2, "down", "▼ 2", GOOD_CLASS),
        (2, None, "▲ 2", SAME_CLASS),
        (0, "up", "= 0", SAME_CLASS),
        ("-1.5 °C", "up", "▼ 1.5 °C", BAD_CLASS),
        ("+4", "up", "▲ 4", GOOD_CLASS),
        ("0.0", "up", "= 0.0", SAME_CLASS),
        (float("inf"), "up", "▲ inf", GOOD_CLASS),
    ],
)
def test_good_news_depends_on_what_is_better(delta, better, text, class_):
    change = _change(delta, str, better)
    assert change.props["content"] == text
    assert class_ in change.props["class_"]


def test_better_is_a_direction():
    with pytest.raises(ValueError, match="better must be one of"):
        nsh.metric("A", 1, better="more")


def test_it_follows_signals():
    value = nsh.signal(1)
    trend = nsh.signal([1, 2, 3])
    with open(
        lambda: nsh.metric("A", value, delta=lambda: value() - 1, trend=trend, color="emerald-500")
    ) as app:
        assert app.texts() == ["A", "1", "= 0"]
        value.set(5)
        trend.set([])
        app.wait_for("▲ 4")
        assert app.shows("5")


def test_a_change_that_prints_as_0_is_none():
    with open(lambda: nsh.metric("A", 1, delta=0.001, delta_format="{:.0%}")) as app:
        assert app.shows("= 0%")


def test_a_change_can_be_numpys():
    numpy = pytest.importorskip("numpy")
    with open(lambda: nsh.metric("A", numpy.float64(2), delta=numpy.float64(-0.5))) as app:
        assert app.shows("▼ 0.5")


def test_decimals_print_as_floats_do():
    amount, change = Decimal("1234.5"), Decimal("-0.12")
    with open(lambda: nsh.metric("A", amount, delta=change, delta_format="{:.0%}")) as app:
        assert app.texts() == ["A", "1,234.5", "▼ 12%"]
