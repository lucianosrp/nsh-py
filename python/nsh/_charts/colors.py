"""Which series has which colour, and the classes that paint it."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any, NamedTuple


class Color(NamedTuple):
    """A colour as Tailwind names it, and another for dark windows."""

    light: str
    dark: str | None = None

    def paint(self, what: str, alpha: int | None = None) -> str:
        """The classes that give `what` (`"fill"`, `"stroke"`, `"bg"`) this
        colour, at `alpha` percent."""
        share = "" if alpha is None else f"/{alpha}"
        light = f"{what}-{self.light}{share}"
        return light if self.dark is None else f"{light} dark:{what}-{self.dark}{share}"


PALETTE = (
    Color("[#257de0]", "[#338ced]"),  # blue
    Color("[#f47230]", "[#e76624]"),  # orange
    Color("[#00b894]", "[#00a888]"),  # aqua
    Color("[#f2a600]", "[#d28e05]"),  # yellow
    Color("[#ee7fac]", "[#e24d8b]"),  # magenta
    Color("[#008a17]", "[#0aac23]"),  # green
    Color("[#6a4ce2]", "[#9887ef]"),  # violet
    Color("[#ec4647]", "[#eb6263]"),  # red
)
"""The default colours, in this order: neighbours stay apart for people with
colour blindness, on the light and the dark background (checked with the
dataviz palette validator). There is no ninth: more hues can't be told
apart, so charts fold or refuse more series than this."""

MUTED = Color("muted-foreground")
"""What isn't a series of its own: the rest, put together."""

Colors = str | Sequence[str] | Mapping[Any, str]
"""What a chart's `colors` takes: one colour, one per series in order, or a
dict from series to colour. A colour is Tailwind's (`"emerald-500"`), a
theme token (`"primary"`) or `"#rrggbb"`."""


def wash(color: Color) -> str:
    """The background of an area on its own: fading toward its bottom."""
    light, dark = color
    classes = f"bg-linear-to-b from-{light}/30 to-{light}/5"
    return classes if dark is None else f"{classes} dark:from-{dark}/30 dark:to-{dark}/5"


def color_of(given: str) -> Color:
    return Color(f"[{given}]" if given.startswith("#") else given)


class Palette:
    """The colours of one chart. A series keeps its colour for as long as the
    chart lives: filtering one out must not repaint the others."""

    def __init__(self, colors: Colors | None = None) -> None:
        self._named: Mapping[Any, str] = colors if isinstance(colors, Mapping) else {}
        given = [] if colors is None or self._named else colors
        self._order = [color_of(c) for c in ([given] if isinstance(given, str) else given)]
        self._order = self._order or list(PALETTE)
        self._slots: dict[Any, int] = {}
        self._shown: list[Any] = []

    def colors(self, names: Iterable[Any]) -> list[Color]:
        """The colours of the series `names`."""
        names = list(names)
        # One that comes back may find its slot given to another since: who
        # is on screen keeps it.
        taken: set[int] = set()
        for name in sorted(names, key=lambda name: name not in self._shown):
            slot = self._slots.get(name)
            if slot is None or slot in taken:
                self._slots.pop(name, None)
            else:
                taken.add(slot)
        for name in names:
            if name not in self._slots:
                self._slots[name] = self._free(taken)
                taken.add(self._slots[name])
        self._shown = names
        return [self._of(name) for name in names]

    def _free(self, taken: set[int]) -> int:
        """The first slot no series ever had, or else none has now."""
        for used in (self._slots.values(), taken):
            for slot in range(len(self._order)):
                if slot not in used:
                    return slot
        return len(self._slots)

    def _of(self, name: Any) -> Color:
        given = self._named.get(name, self._named.get(str(name)))
        if given is not None:
            return color_of(given)
        return self._order[self._slots[name] % len(self._order)]
