"""`line_chart`: how values move along something, usually time."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from nsh._charts.colors import Colors
from nsh._charts.series import Agg, Columns
from nsh._charts.xy import Curve, xy_chart
from nsh._element import Element, Prop
from nsh._format import Format


def line_chart(
    data: Any,
    *,
    x: Any = None,
    y: Columns = None,
    by: Any = None,
    agg: Agg = "sum",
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
    """A line per series, with axes, a legend and a tooltip.

        nsh.line_chart(df, x="date", y="revenue")
        nsh.line_chart(df, x="date", y=["revenue", "cost"])      # two lines
        nsh.line_chart(df, x="date", y="revenue", by="region")   # one per region

    **Data.** `data` is whatever `nsh.data_table` takes (a DataFrame, a list
    of dicts, a dict of columns, an array, a list of numbers), or a
    **callable returning it** (a signal, a computed): the chart then follows
    it. A line of a million points draws as fast as a short one.

    - `x`: the column to go along: numbers, dates or text. The default is
      the DataFrame's index if it has a name or isn't just numbers, else the
      first column that isn't numbers, else the row number.
    - `y`: the column of values, or several. The default is every column of
      numbers.
    - `by`: a column whose values split `y` into series, eight at most.
    - `agg`: how rows at the same x become one: `"sum"`, `"mean"`, `"min"`,
      `"max"` or `"count"`.

    A missing value has no point: the line goes on to the next one.

    **Look.** `format` says how values print (`"${:,.0f}"`, or a function)
    and `x_format` what is along x. `labels` renames columns and series.
    `colors` is a colour, a list of them or a dict by series: Tailwind's
    (`"emerald-500"`), the theme's (`"primary"`) or `"#rrggbb"`. `y_range`
    fixes the axis; without it, it fits the values. `curve` is `"linear"`,
    `"smooth"` or `"step"`. `legend` shows by itself for two series or
    more; pressing a name hides its line.

    **Size.** A chart is as wide as its parent and 256 points tall. `class_`
    changes it: `"h-96"`, or `"flex-1"` to fill what is left.

    `on_press(x)` is called with the x under the pointer, as `data` has it.
    """
    return xy_chart(
        "line",
        data,
        who="nsh.line_chart",
        x=x,
        y=y,
        by=by,
        agg=agg,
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
