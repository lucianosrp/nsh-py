"""The programs in the docs run."""

import re
from pathlib import Path

import pytest

import nsh
from nsh.testing import open

ROOT = Path(__file__).resolve().parent.parent


def programs(page):
    """The code blocks of `page` that are whole programs."""
    blocks = re.findall(r"^```python\n(.*?)^```", (ROOT / page).read_text("utf-8"), re.M | re.S)
    return [block for block in blocks if "\nnsh.run(" in block]


def test_the_dashboard_of_the_data_guide(monkeypatch):
    pytest.importorskip("pandas")
    shown = []
    monkeypatch.setattr(nsh, "run", lambda root, **options: shown.append((root, options["size"])))
    (program,) = programs("docs/data-apps.md")
    names = {"__name__": "docs"}
    exec(program, names)
    sales = names["SALES"]
    ((root, size),) = shown
    with open(root, size=size, desktop=True) as app:
        app.wait_for(f"${sales['revenue'].sum():,.0f}")
        app.press("text:All")
        app.press("South")
        app.wait_for(f"${sales[sales['region'] == 'South']['revenue'].sum():,.0f}")
