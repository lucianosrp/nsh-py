# Data apps

Tables, charts and filters over your DataFrame, in a native window. This is a
whole dashboard:

```python
import pandas as pd

import nsh

SALES = pd.DataFrame(
    {
        "date": pd.date_range("2026-01-01", periods=120),
        "region": ["North", "South", "East"] * 40,
        "product": ["Desk", "Chair", "Lamp", "Shelf"] * 30,
        "revenue": [400 + 3 * day + 150 * (day % 7 > 4) for day in range(120)],
    }
)


def Dashboard():
    region = nsh.signal("All")

    @nsh.computed
    def data():
        return SALES if region() == "All" else SALES[SALES["region"] == region()]

    return nsh.view(
        nsh.view(
            nsh.text("Sales", class_="text-2xl font-bold flex-1"),
            nsh.select(region, options=["All", "North", "South", "East"]),
            class_="flex-row items-center",
        ),
        nsh.view(
            nsh.metric("Revenue", lambda: data()["revenue"].sum(), format="${:,.0f}"),
            nsh.line_chart(data, x="date", y="revenue", class_="flex-1"),
            nsh.bar_chart(data, x="product", y="revenue", class_="flex-1"),
            class_="flex-row gap-6",
        ),
        nsh.data_table(data, class_="flex-1"),
        class_="flex-1 p-6 gap-4",
    )


nsh.run(Dashboard, title="Sales", size=(1100, 720))
```

**One computed, many views.** `data` is the filtered DataFrame. The number, the
charts and the table are all given `data` itself, not `data()`, so each follows
it: choosing a region updates all four, and pandas filters once.

Two bigger ones to run and take apart:

| | |
|---|---|
| [`examples/sales_dashboard.py`](../examples/sales_dashboard.py) (pandas) | filters, a period to compare with, charts that filter when pressed, export |
| [`examples/data_explorer.py`](../examples/data_explorer.py) (Polars) | 100,000 rows: search, sort, select one and see it at the side |

![The data explorer: a table of 100,000 flights, and the selected one at the side](images/data-explorer.png)

## The data

Every table and chart takes the same things:

- a pandas or Polars **DataFrame**, or a NumPy array;
- a **list** of dicts, dataclasses or tuples;
- a **dict** of columns, `{"day": [...], "sold": [...]}`;
- for charts also a list of numbers, or `{"Oslo": 12, "Rome": 30}`;
- or a **callable returning any of these**: a signal, a computed, a lambda.
  The table or chart then follows it.

nsh-py needs none of these libraries itself; it uses the one your data comes
from. `None`, NaN, `pd.NA` and `NaT` are missing values: a "—" in a table, no point
in a chart (a line goes on to the next one), and last in any sort order.

Your data is never changed. Changing it yourself in place (`df["x"] = ...`,
`rows.append(...)`) isn't noticed either: set the signal to a new one.

## Tables

```python
nsh.data_table(
    orders,
    columns=["id", "customer", "status", "total"],
    labels={"id": "Order"},
    format={"total": "${:,.2f}"},
    cell_class={"status": lambda status: "text-destructive" if status == "Late" else None},
    pinned=["id"],
    key="id",
    selected=chosen,          # a signal: holds the id of the selected row
)
```

It scrolls, sorts by a press on a title, resizes and reorders columns, and
selects with the mouse or the arrow keys. Give it a height (`h-96`) or let it
fill what is left (`flex-1`); it is ten rows tall otherwise.

`selected` holds a row's position in the data. With a `key` it holds the
row's value in that column instead, which still means the same row after a
filter.

`nsh.table` is the other one: every row is on the page, as tall as its content,
with any elements in its cells. Use it for a dozen rows, and `data_table` for
data.

## Charts

| To show | Use |
|---|---|
| change over time | `nsh.line_chart(df, x="date", y="revenue")` |
| the same, and how much it adds up to | `nsh.area_chart(..., stacked=True)` |
| one thing against another | `nsh.bar_chart(df, x="product", y="revenue")` |
| parts of a whole, a few of them | `nsh.pie_chart(df, names="channel", values="revenue")` |
| whether two numbers go together | `nsh.scatter_chart(df, x="price", y="sold")` |
| one number, and where it is going | `nsh.metric("Revenue", 48_250, delta=0.12, trend=weekly)` |

- **No grouping first.** Rows with the same `x` become one, their sum unless
  `agg` is `"mean"`, `"min"`, `"max"` or `"count"`.
- **Several series:** `y=["revenue", "cost"]` for two columns, or `by="region"`
  for one per region. A series keeps its colour when a filter takes others away.
- **Values print** with `format`: a format string (`"${:,.0f}"`) or a function.
- **They answer back:** hovering shows the values, pressing a name in the legend
  hides it, and `on_press` gets the x that was pressed. That makes a chart a filter:

  ```python
  nsh.bar_chart(sales, x="product", y="revenue", on_press=product.set)
  ```

- **Size:** as wide as their parent and `h-64`; change it with `class_`.

`x`, `y` and the other options are plain values. To change one while the app
runs, make the chart in a callable, which runs again when a signal it reads
changes:

```python
nsh.card(lambda: nsh.line_chart(sales, x=per(), y="revenue"), title="Revenue")
```

## Filters and the rest of the page

| | |
|---|---|
| `nsh.select(region, options=[...])` | one of a few |
| `nsh.combobox(country, options=[...])` | one of many, found by typing; `multiple=True` for several |
| `nsh.date_picker(period, range=True, presets={...})` | a day, or a first and a last one |
| `nsh.popover(nsh.button("View"), ...)` | the options most people don't need, behind a button |
| `nsh.split_view(table, details, sizes=[None, 300])` | panes the user can resize |
| `nsh.toast("Exported", variant="success")` | that something happened, in the corner |

The first three take a signal and keep it up to date, so a filter is a signal
your computed reads. `nsh.toast` works from anywhere, worker threads included.

## Speed

Only what is on screen costs anything. A table asks for the rows in view; a
chart is grouped and thinned out in Rust before it is drawn, and no Python runs
per cell or per point while it draws. Milliseconds, for 10 columns:

| Rows | 1,000 | 100,000 | 1,000,000 |
|---|--:|--:|--:|
| A frame of scrolling the table | 0.4 | 0.4 | 0.8 |
| Jumping to its other end | 4 | 4 | 4 |
| Opening it | 23 | 24 | 23 |
| Sorting it by a number, pandas / Polars | 7 / 14 | 19 / 14 | 151 / 29 |
| Reading a line chart of 2 series | 0.6 | 9 | 57 |
| Reading a bar chart by region | 0.6 | 17 | 144 |

(A screen of 60 Hz has 16.7 ms for a frame. The best of 7 runs of the release
build, without the platform's drawing, pandas unless it says otherwise, on a
Ryzen 9 laptop under Linux: `python benchmarks/data.py`.)

What is left is your own code. Filter with the DataFrame library, in one
`computed` that everything reads, rather than row by row in Python. For work that
takes seconds, use a thread and set a signal from it.

## In the terminal

`NSH_PLATFORM=tui python app.py` draws the same app in a terminal, charts
included.
