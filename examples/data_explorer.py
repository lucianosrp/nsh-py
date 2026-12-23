"""100,000 rows in a window: search them, filter them, sort them, open one.

The table only ever asks for the rows in view, so scrolling is as smooth as
with ten rows, and a search is as fast as the DataFrame library.

Needs Polars (pandas works the same way):

    uv run --with polars python examples/data_explorer.py
"""

import datetime as dt
import random

import polars as pl

import nsh

ROWS = 100_000
AIRPORTS = ["AMS", "ATH", "BCN", "CDG", "DUB", "FCO", "FRA", "HEL", "LHR", "LIS", "OSL", "VIE"]
AIRLINES = ["Aurora", "Blue Heron", "Meridian", "Northwind", "Skylark"]


def make_flights():
    rng = random.Random(7)
    start = dt.datetime(2026, 1, 1)
    airlines = rng.choices(AIRLINES, [5, 3, 4, 2, 1], k=ROWS)
    usual = {airline: 2 + 4 * place for place, airline in enumerate(AIRLINES)}
    routes = [rng.sample(AIRPORTS, 2) for _ in range(ROWS)]
    return pl.DataFrame(
        {
            "flight": [f"NS{number:06}" for number in range(ROWS)],
            "departs": [start + dt.timedelta(minutes=5 * number) for number in range(ROWS)],
            "airline": airlines,
            "from": [route[0] for route in routes],
            "to": [route[1] for route in routes],
            "seats": rng.choices([76, 144, 180, 220], k=ROWS),
            "delay": [max(0, round(rng.gauss(usual[airline], 18))) for airline in airlines],
        }
    ).with_columns(
        late=pl.when(pl.col("delay") > 45)
        .then(pl.lit("very late"))
        .when(pl.col("delay") > 15)
        .then(pl.lit("late"))
        .otherwise(pl.lit("on time"))
    )


FLIGHTS = make_flights()
LATE_CLASS = {"very late": "text-rose-700 dark:text-rose-400", "on time": "text-muted-foreground"}


def Details(flight):
    """Everything about the selected flight."""

    def rows():
        if flight() is None:
            return nsh.text("Select a flight.", class_="text-sm text-muted-foreground")
        found = FLIGHTS.row(by_predicate=pl.col("flight") == flight(), named=True)
        return [
            nsh.text(f"{found['from']} → {found['to']}", class_="text-2xl font-bold"),
            *(
                nsh.view(
                    nsh.text(name, class_="flex-1 text-sm text-muted-foreground"),
                    nsh.text(str(value), class_="text-sm"),
                    class_="flex-row",
                )
                for name, value in found.items()
            ),
        ]

    return rows


def App():
    search = nsh.signal("")
    airports = nsh.signal([])
    flight = nsh.signal(None)

    @nsh.computed
    def shown():
        found = FLIGHTS
        if words := search().strip():
            text = pl.concat_str("flight", "airline", "from", "to", separator=" ")
            found = found.filter(text.str.to_lowercase().str.contains(words.lower(), literal=True))
        if airports():
            found = found.filter(pl.col("from").is_in(airports()) | pl.col("to").is_in(airports()))
        return found

    header = nsh.view(
        nsh.input(
            search,
            placeholder="Search flights…",
            class_="flex-1 rounded-md border border-border px-3 py-2 text-sm text-foreground",
            accessibility_label="Search flights",
        ),
        nsh.combobox(
            airports,
            options=AIRPORTS,
            multiple=True,
            placeholder="All airports",
            accessibility_label="Airports",
        ),
        nsh.text(
            lambda: f"{len(shown()):,} of {ROWS:,} flights",
            class_="w-48 text-right text-sm text-muted-foreground",
        ),
        class_="flex-row items-center gap-3 border-b border-border p-3",
    )

    table = nsh.data_table(
        shown,
        labels={"late": "status", "delay": "delay (min)"},
        cell_class={"late": LATE_CLASS.get},
        key="flight",  # the selection stays on its flight, whatever is searched
        selected=flight,
        class_="flex-1 rounded-none border-0",
        accessibility_label="Flights",
    )

    side = nsh.view(
        Details(flight),
        nsh.view(class_="flex-1"),
        nsh.text("Mean delay by airline, in minutes", class_="text-sm font-medium"),
        nsh.bar_chart(
            lambda: shown().sort("airline"),
            x="airline",
            y="delay",
            agg="mean",
            format="{:.1f}",
            horizontal=True,
            show_values=True,
            class_="h-56",
        ),
        class_="flex-1 gap-3 p-4",
    )

    return nsh.view(
        header,
        nsh.split_view(table, side, sizes=[None, 300], min_size=[320, 240]),
        class_="flex-1",
    )


if __name__ == "__main__":
    nsh.run(App, title="Data explorer", size=(1180, 760))
