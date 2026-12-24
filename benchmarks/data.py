"""How long tables and charts take, by the size of the data.

    uv run python benchmarks/data.py
    uv run python benchmarks/data.py --rows 100000

It runs headless: that is Python, NSH's layout and what they hand to the
platform, without the drawing. `uv run` builds the dev profile; the numbers
users get come from a release wheel (`maturin build --release`).

- table open: until the first frame is there.
- table jump: from the first row to the last or back, so every row in view is
  new: the most work a frame can have. A screen of 60 Hz has 16.7 ms for one.
- table scroll: a frame of scrolling slowly.
- table sort: from pressing a title until the sorted rows are there. (Not until
  the app is at rest: that takes in a wait for the screen's next frame.)
- chart: from a DataFrame to what is drawn of it: read, grouped and thinned out.
  The drawing after that is the same for any number of rows.
"""

from __future__ import annotations

import argparse
import statistics
import time
from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd
import polars as pl

import nsh
from nsh.testing import open  # noqa: A004

SIZE = (1200, 800)
STEP = 10
"""The points a headless scroll moves in a frame."""


def clock(work: Callable[[], Any]) -> float:
    """How long `work` takes, in milliseconds."""
    start = time.perf_counter()
    work()
    return (time.perf_counter() - start) * 1000


def orders(rows: int) -> dict[str, Any]:
    rng = np.random.default_rng(7)
    return {
        "order": np.arange(rows),
        "date": np.datetime64("2020-01-01", "ms") + np.arange(rows) * np.timedelta64(1, "m"),
        "region": np.array(["North", "South", "East", "West"])[rng.integers(0, 4, rows)],
        "product": np.array([f"Product {i}" for i in range(12)])[rng.integers(0, 12, rows)],
        **{f"value_{i}": rng.normal(100, 20, rows).round(2) for i in range(6)},
    }


def table(data: Any) -> dict[str, float]:
    found = {}
    selected = nsh.signal(None)
    drawn: list[float] = []

    def order(value: int) -> str:
        if not drawn:  # the call comes once the rows being read are on their way
            nsh.call_soon(lambda: drawn.append(time.perf_counter()))
        return str(value)

    def sort(title: str) -> float:
        drawn.clear()
        start = time.perf_counter()
        app.press(f"text:{title}")
        return (drawn[0] - start) * 1000

    start = time.perf_counter()
    with open(
        lambda: nsh.data_table(
            data, selected=selected, format={"order": order}, test_id="table", class_="flex-1"
        ),
        size=SIZE,
        desktop=True,
    ) as app:
        found["open"] = (time.perf_counter() - start) * 1000
        app.press("text:2020-01-01 00:01")  # a row, so the keys go to the table
        jumps = [clock(lambda key=key: app.press_key(key)) for key in ("end", "home") * 10]
        found["jump to the other end"] = statistics.median(jumps)
        far = 40 * STEP
        took = [clock(lambda: app.scroll("id:table", far)) * STEP / far for _ in range(50)]
        found["scroll, a frame"] = statistics.median(took)
        found["sort numbers"] = sort("value_0")
        found["sort text"] = sort("product")
    return found


CHARTS: dict[str, Callable[[Any], nsh.Element]] = {
    "line, 2 series": lambda d: nsh.line_chart(d, x="date", y=["value_0", "value_1"]),
    "area": lambda d: nsh.area_chart(d, x="date", y="value_0"),
    "bar, by region": lambda d: nsh.bar_chart(d, x="product", y="value_0", by="region"),
    "pie": lambda d: nsh.pie_chart(d, names="product", values="value_0"),
    "scatter": lambda d: nsh.scatter_chart(d, x="value_0", y="value_1"),
}


def chart(make: Callable[[Any], nsh.Element], data: Any) -> float:
    """From data to the marks and the axes."""

    def draw() -> None:
        plot = plot_in(make(data))
        assert plot is not None
        plot.props["figure"]()
        plot.props["axes"](800, 400)

    return statistics.median(clock(draw) for _ in range(5))


def plot_in(element: Any) -> nsh.Element | None:
    if not isinstance(element, nsh.Element):
        return None
    if element.kind == "plot":
        return element
    return next(filter(None, map(plot_in, element.children)), None)


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    parser.add_argument("--rows", type=int, nargs="+", default=[1_000, 100_000, 1_000_000])
    sizes = parser.parse_args().rows

    def line(name: str, values: list[str]) -> None:
        print(f"{name:40}" + "".join(f"{value:>12}" for value in values))

    line("milliseconds, by rows", [f"{rows:,}" for rows in sizes])
    data = [orders(rows) for rows in sizes]
    for library, frame in {"pandas": pd.DataFrame, "polars": pl.DataFrame}.items():
        results = [table(frame(columns)) for columns in data]
        for name in results[0]:
            line(f"table ({library}): {name}", [f"{result[name]:.1f}" for result in results])
    frames = [pd.DataFrame(columns) for columns in data]
    for name, make in CHARTS.items():
        line(f"chart: {name}", [f"{chart(make, frame):.1f}" for frame in frames])


if __name__ == "__main__":
    main()
