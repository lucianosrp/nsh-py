"""Checks on the example scripts themselves."""

import runpy
import sys
from pathlib import Path

import pytest

from nsh.testing import open

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def test_no_example_shadows_a_stdlib_module():
    # `python examples/x.py` puts examples/ first on sys.path, so an
    # examples/select.py would replace the stdlib `select` for every example.
    clashes = sorted(
        p.name
        for p in EXAMPLES.iterdir()
        if p.stem in sys.stdlib_module_names and (p.suffix == ".py" or p.is_dir())
    )
    assert not clashes, f"rename these examples, they shadow stdlib modules: {clashes}"


def app_of(name):
    """The `App` of an example, without running it."""
    return runpy.run_path(str(EXAMPLES / f"{name}.py"))


def test_sales_dashboard_filters_everything_at_once():
    pytest.importorskip("pandas")
    example = app_of("sales_dashboard")
    with open(example["App"], size=(1280, 900), desktop=True) as app:
        orders = example["ORDERS"]
        first, last = (str(day) for day in example["PERIODS"]["Last 13 weeks"])
        shown = orders[orders["date"].between(first, last)]
        assert app.shows(f"{len(shown):,}")

        app.type_text("label:Products", "Lamp")
        app.press_key("Down")
        app.press_key("Enter")
        lamps = shown[shown["product"] == "Lamp"]
        app.wait_for(f"${lamps['revenue'].sum():,.0f}")  # the metric and the donut
        app.press_key("Escape")

        app.press("Clear filters")
        app.wait_for(f"${shown['revenue'].sum():,.0f}")
        app.wait_gone("Clear filters")

        app.press("View")
        app.wait_for("A line per region")


def test_data_explorer_searches_and_selects():
    pytest.importorskip("polars")
    with open(app_of("data_explorer")["App"], size=(1180, 760), desktop=True) as app:
        assert app.shows("100,000 of 100,000 flights")
        app.press("text:NS000003")
        app.wait_gone("Select a flight.")
        app.type_text("label:Search flights", "ns09999")
        app.wait_for("10 of 100,000 flights")
        assert app.shows("NS000003")  # still open at the side
