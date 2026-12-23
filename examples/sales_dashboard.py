"""A sales dashboard: filters, numbers, charts and a table over one DataFrame.

Pick a period, some regions or products and everything follows, because
everything reads the same computed, `shown`. Press a bar to look at one
product, a title to sort the table, and drag the line above the table.

Needs pandas:

    uv run --with pandas python examples/sales_dashboard.py
"""

import datetime as dt
import random
import tempfile
from pathlib import Path

import pandas as pd

import nsh

TODAY = dt.date(2026, 6, 28)
REGIONS = {"North": 1.0, "South": 0.6, "East": 0.8, "West": 1.3}
PRODUCTS = {"Desk": 420, "Chair": 260, "Lamp": 60, "Shelf": 140, "Monitor": 310, "Keyboard": 90}
CHANNELS = ["Web", "Store", "Partner"]
DOLLARS = "${:,.0f}"


def make_orders(count=20_000, days=730):
    rng = random.Random(7)
    rows = []
    for number in range(count):
        age = int(days * rng.random() ** 1.3)  # more of them lately
        product = rng.choice(list(PRODUCTS))
        units = rng.choice([1, 1, 1, 2, 2, 3, 5])
        rows.append(
            {
                "order": f"#{100_000 + number}",
                "date": TODAY - dt.timedelta(days=age),
                "region": rng.choices(list(REGIONS), list(REGIONS.values()))[0],
                "product": product,
                "channel": rng.choices(CHANNELS, [6, 3, 1])[0],
                "units": units,
                "revenue": round(units * PRODUCTS[product] * rng.uniform(0.8, 1.1), 2),
            }
        )
    orders = pd.DataFrame(rows).astype({"date": "datetime64[ns]"})
    orders = orders.sort_values("date", ascending=False)
    for name, rule in {"day": "D", "week": "W", "month": "M"}.items():
        orders[name] = orders["date"].dt.to_period(rule).dt.start_time
    return orders


ORDERS = make_orders()


def last(days):
    return TODAY - dt.timedelta(days=days - 1), TODAY


PERIODS = {
    "Last 4 weeks": last(28),
    "Last 13 weeks": last(91),
    "Last 52 weeks": last(364),
    "This year": (TODAY.replace(month=1, day=1), TODAY),
}


def within(orders, first, last):
    return orders[orders["date"].between(pd.Timestamp(first), pd.Timestamp(last))]


def App():
    period = nsh.signal(PERIODS["Last 13 weeks"])
    regions = nsh.signal([])
    products = nsh.signal([])
    per = nsh.signal("week")
    split = nsh.signal(True)

    # The data, filtered. The rest of the app only ever reads these.

    @nsh.computed
    def matching():
        found = ORDERS
        for column, chosen in {"region": regions(), "product": products()}.items():
            if chosen:
                found = found[found[column].isin(chosen)]
        return found

    @nsh.computed
    def shown():
        return within(matching(), *period())

    @nsh.computed
    def before():
        """As many days, just before."""
        first, last = period()
        day = dt.timedelta(days=1)
        return within(matching(), first - (last - first) - day, first - day)

    # What the buttons do.

    def clear():
        regions.set([])
        products.set([])

    def export():
        path = Path(tempfile.gettempdir()) / "orders.csv"
        shown().to_csv(path, index=False)
        nsh.toast(f"Exported {len(shown()):,} orders", description=str(path), variant="success")

    # What is on the page.

    def number(label, of, **look):
        def change():
            was = of(before())
            return (of(shown()) - was) / was if was else None

        return nsh.metric(
            label,
            lambda: of(shown()),
            delta=change,
            delta_format="{:.0%}",
            caption="vs the period before",
            class_="flex-1 min-w-48",
            **look,
        )

    header = nsh.view(
        nsh.text("Sales", class_="text-2xl font-bold flex-1"),
        lambda: (
            nsh.button("Clear filters", variant="ghost", on_press=clear)
            if regions() or products()
            else None
        ),
        nsh.combobox(
            regions,
            options=list(REGIONS),
            multiple=True,
            placeholder="All regions",
            accessibility_label="Regions",
        ),
        nsh.combobox(
            products,
            options=list(PRODUCTS),
            multiple=True,
            placeholder="All products",
            accessibility_label="Products",
        ),
        nsh.date_picker(
            period,
            range=True,
            months=2,
            max=TODAY,
            presets=PERIODS,
            accessibility_label="Period",
            class_="w-60",
        ),
        nsh.popover(
            nsh.button("View", variant="outline"),
            nsh.text("A point per", class_="text-sm font-medium"),
            nsh.radio_group(per, options=["day", "week", "month"]),
            nsh.switch("A line per region", checked=split),
            align="end",
        ),
        nsh.button("Export", on_press=export),
        class_="flex-row flex-wrap items-center gap-2",
    )

    numbers = nsh.view(
        number(
            "Revenue",
            lambda orders: orders["revenue"].sum(),
            format=DOLLARS,
            trend=lambda: shown().groupby("week")["revenue"].sum(),
        ),
        number("Orders", len, trend=lambda: shown().groupby("week").size()),
        number(
            "Average order",
            lambda orders: orders["revenue"].mean() if len(orders) else 0,
            format=DOLLARS,
            trend=lambda: shown().groupby("week")["revenue"].mean(),
        ),
        class_="flex-row flex-wrap gap-4",
    )

    def revenue_over_time():
        # A callable child is made again when what it reads changes.
        return nsh.line_chart(
            shown,
            x=per(),
            y="revenue",
            by="region" if split() else None,
            format=DOLLARS,
            curve="smooth",
        )

    charts = nsh.view(
        nsh.card(revenue_over_time, title="Revenue", class_="flex-[2] min-w-96"),
        nsh.card(
            nsh.bar_chart(
                lambda: shown().sort_values("product"),
                x="product",
                y="revenue",
                horizontal=True,
                format=DOLLARS,
                on_press=lambda product: products.set([product]),
            ),
            title="Products",
            class_="flex-1 min-w-72",
        ),
        nsh.card(
            nsh.pie_chart(shown, names="channel", values="revenue", donut=True, format=DOLLARS),
            title="Channels",
            class_="flex-1 min-w-64",
        ),
        class_="flex-row flex-wrap gap-4",
    )

    orders = nsh.data_table(
        shown,
        columns=["order", "date", "region", "product", "channel", "units", "revenue"],
        index=False,
        format={"revenue": "${:,.2f}"},
        class_="flex-1 rounded-none border-0",
        accessibility_label="Orders",
    )

    return nsh.split_view(
        nsh.scroll(nsh.view(header, numbers, charts, class_="p-6 gap-4"), class_="flex-1"),
        orders,
        vertical=True,
        sizes=[None, 260],
        min_size=120,
    )


if __name__ == "__main__":
    nsh.run(App, title="Sales", size=(1280, 900))
