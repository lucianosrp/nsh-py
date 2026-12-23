"""`bar_chart`: amounts side by side."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from nsh._charts.colors import Colors
from nsh._charts.series import Agg, Columns
from nsh._charts.xy import xy_chart
from nsh._element import Element, Prop
from nsh._format import Format


def bar_chart(
    data: Any,
    *,
    x: Any = None,
    y: Columns = None,
    by: Any = None,
    agg: Agg = "sum",
    stacked: bool = False,
    horizontal: bool = False,
    show_values: bool = False,
    labels: Mapping[Any, str] | None = None,
    colors: Colors | None = None,
    format: Format | None = None,  # noqa: A002
    x_format: Format | None = None,
    y_range: tuple[float, float] | None = None,
    legend: bool | None = None,
    on_press: Callable[[Any], Any] | None = None,
    accessibility_label: Prop[str] | None = None,
    class_: Prop[str] | None = None,
    test_id: str | None = None,
) -> Element:
    """A bar for each thing along x.

        nsh.bar_chart({"Oslo": 12, "Rome": 30})
        nsh.bar_chart(df, x="product", y="revenue")                  # summed
        nsh.bar_chart(df, x="product", y="revenue", by="region")     # side by side
        nsh.bar_chart(df, x="product", y="revenue", by="region", stacked=True)
        nsh.bar_chart(df, x="product", agg="count", horizontal=True)

    Rows of the same `x` become one bar, their sum unless `agg` says
    otherwise, so raw records need no grouping first. Text stays in the
    order it comes in (sort `data` to rank it, a pandas categorical keeps
    its own order); numbers and dates go up.

    Several series stand side by side, or on one another when `stacked`
    (values below 0 go down from there).
    `horizontal` lays the bars down, which gives long names room, and
    `show_values` writes each bar's value at its end. `on_press(x)` is
    called with the x of the bar pressed. The rest is as in
    `nsh.line_chart`.
    """
    return xy_chart(
        "bar",
        data,
        who="nsh.bar_chart",
        x=x,
        y=y,
        by=by,
        agg=agg,
        stacked=stacked,
        horizontal=horizontal,
        show_values=show_values,
        labels=labels,
        colors=colors,
        format=format,
        x_format=x_format,
        y_range=y_range,
        show_legend=legend,
        on_press=on_press,
        accessibility_label=accessibility_label,
        class_=class_,
        test_id=test_id,
    )
