"""How values print: cells, axis ticks, tooltips and metrics share this.

A `Format` is a format string (`"${:,.2f}"`) or a function from a value to
what shows. Missing values never reach it: they show as "—".

Maintainers own this module.
"""

from __future__ import annotations

import math
import numbers
from collections.abc import Callable, Mapping, Sequence
from decimal import Decimal
from typing import Any

NA_TEXT = "—"
"""Shown for a missing value: `None`, NaN, `pd.NA`, `pd.NaT`."""

Format = str | Callable[[Any], Any]
"""A format string (`"{:,.0f}"`) or a function from a value to what shows."""

MISSING_TYPES = {"NAType", "NaTType"}  # pandas' pd.NA and pd.NaT, without importing pandas


def is_missing(value: Any) -> bool:
    """Whether `value` stands for no value."""
    if value is None:
        return True
    if isinstance(value, (float, Decimal)):
        return math.isnan(value)
    if isinstance(value, numbers.Real) and not isinstance(
        value, numbers.Integral
    ):  # np.float32 and the like
        return bool(value != value)
    return type(value).__name__ in MISSING_TYPES


def is_number(value: Any) -> bool:
    # A Decimal is no `numbers.Real`: it doesn't mix with floats.
    return isinstance(value, (numbers.Real, Decimal)) and not isinstance(value, bool)


def plain(value: Any) -> str:
    """A cell's default text: ints as they are, floats with two decimals
    (three significant digits when closer to 0), anything else its `str()`."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        return str(value)
    if isinstance(value, numbers.Integral):
        return str(int(value))
    number = float(value)
    if number != 0 and abs(number) < 0.005:  # {:.2f} would show 0.00
        return f"{number:.3g}"
    return f"{number:.2f}"


def grouped(value: Any) -> str:
    """A number to read on its own (a tooltip, a metric): thousands grouped,
    and decimals only where there are any: `12,480`, `3.5`, `0.00012`."""
    if not is_number(value):
        return str(value)
    if isinstance(value, numbers.Integral):  # as it is: a float rounds past 2**53
        return f"{int(value):,}"
    number = value if isinstance(value, Decimal) else float(value)
    if not math.isfinite(number):
        return str(number)
    if number == int(number):
        return f"{int(number):,}"
    if abs(number) < 0.01:
        return f"{number:.3g}"
    return f"{number:,.2f}".rstrip("0").rstrip(".")


def place(value: float) -> str:
    """A number that says where, not how much: an x, that may well be a year.
    Four digits are not grouped."""
    text = grouped(value)
    return text if abs(value) >= 1e4 else text.replace(",", "")


UNITS = ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K"))


def along_axis(ticks: Sequence[float], *, places: bool = False) -> list[str]:
    """The texts of an axis's evenly spaced `ticks`, short and in one style:
    `0 1,000 2,000`, or `0 5K 10K` once they reach 10,000. Whole `places`
    (years, as `place` has it) are not grouped: `2010 2020`."""
    if not ticks:
        return []
    largest = max(map(abs, ticks))
    if largest < 1e-6:
        return [f"{tick:.3g}" for tick in ticks]
    step = abs(ticks[1] - ticks[0]) if len(ticks) > 1 else largest
    scale, unit = 1.0, ""
    if largest >= 1e4:
        scale, unit = next(u for u in UNITS if largest >= u[0])
    # As many decimals as it takes to tell the ticks apart.
    decimals = next((n for n in range(9) if _is_whole(step / scale * 10**n)), 9)
    comma = "" if places else ","
    texts = []
    for tick in ticks:
        text = f"{tick / scale:{comma}.{decimals}f}"
        texts.append("0" if not text.strip("-0.,") else text + unit)
    return texts


def _is_whole(value: float) -> bool:
    return abs(value - round(value)) < 1e-6 * max(1.0, abs(value)) and round(value) != 0


def formatter(fmt: Format | None, default: Callable[[Any], str] = plain) -> Callable[[Any], str]:
    """`fmt` as a function to text; `None` is `default`."""
    if fmt is None:
        return default
    if isinstance(fmt, str):
        return fmt.format
    return lambda value: str(fmt(value))


def number_formatter(
    fmt: Format | None, default: Callable[[Any], str] = grouped
) -> Callable[[float], str]:
    """`formatter` for a chart's numbers, which became floats on their way:
    whole ones are ints again, so `"{:,d}"` works as it does in a table."""
    text_of = formatter(fmt, default)
    return lambda value: text_of(int(value) if float(value).is_integer() else value)


def column_formatter(
    fmt: Any, label: Any, default: Callable[[Any], str] = plain
) -> Callable[[Any], str]:
    """The formatter of column `label`: `fmt` is one for all, or a dict of
    them by column."""
    if isinstance(fmt, Mapping):
        fmt = fmt.get(label, fmt.get(str(label)))
    return formatter(fmt, default)


def show(value: Any, fmt: Callable[[Any], str]) -> str:
    """The text of a value that may be missing."""
    return NA_TEXT if is_missing(value) else fmt(value)
