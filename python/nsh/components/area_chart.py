"""`area_chart`: a line chart whose amounts have a body, and add up."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from nsh._charts.colors import Colors
from nsh._charts.series import Agg, Columns
from nsh._charts.xy import Curve, xy_chart
from nsh._element import Element, Prop
from nsh._format import Format


def area_chart(
    data: Any,
    *,
    x: Any = None,
    y: Columns = None,
    by: Any = None,
    agg: Agg = "sum",
    stacked: bool = True,
    labels: Mapping[Any, str] | None = None,
    colors: Colors | None = None,
    format: Format | None = None,  # noqa: A002
    x_format: Format | None = None,
    y_range: tuple[float, float] | None = None,
    curve: Curve = "linear",
    legend: bool | None = None,
    on_press: Callable[[Any], Any] | None = None,
    accessibility_label: Prop[str] | None = None,
    class_: Prop[str] | None = None,
    test_id: str | None = None,
) -> Element:
    """An area under a line, or several piled up to their total.

        nsh.area_chart(df, x="date", y="visitors")
        nsh.area_chart(df, x="date", y="visitors", by="source")   # piled up

    Series are `stacked`: the top edge is their sum, so give it parts of a
    whole. `stacked=False` draws each from 0, over one another. The axis
    always starts at 0, since the area is what is read. Everything else is
    as in `nsh.line_chart`.
    """
    return xy_chart(
        "area",
        data,
        who="nsh.area_chart",
        x=x,
        y=y,
        by=by,
        agg=agg,
        stacked=stacked,
        labels=labels,
        colors=colors,
        format=format,
        x_format=x_format,
        y_range=y_range,
        curve=curve,
        show_legend=legend,
        on_press=on_press,
        accessibility_label=accessibility_label,
        class_=class_,
        test_id=test_id,
    )
