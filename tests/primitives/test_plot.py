"""The plot: what the charts draw with."""

from array import array

import nsh
from nsh.primitives import plot
from nsh.primitives.plot import Axes, Axis, Figure, Mark
from nsh.testing import open

SIZE = "w-[300px] h-[200px]"


def column(*values):
    return array("d", values).tobytes()


def test_it_draws_marks_and_ticks_and_says_which_row_is_under_the_pointer():
    hovered, pressed, rooms = [], [], []
    values = nsh.signal(column(1, 2, 3))

    def figure():
        return Figure([column(0, 1, 2), values()], [Mark("line", 1), Mark("area", 1)], x=0)

    def axes(width, height):
        rooms.append((width, height))
        upright = Axis(domain=(0, 4), ticks=[(0, "none"), (4, "all")], grid=True)
        return Axes(Axis(ticks=[(1, "one")]), upright, left=30, bottom=20)

    chart = plot(
        figure, axes, on_hover=hovered.append, on_press_row=pressed.append, test_id="p", class_=SIZE
    )
    with open(chart, desktop=True) as app:
        assert app.texts() == ["one", "none", "all"]
        assert rooms[-1] == (300, 200)
        app.hover("id:p")
        app.press("id:p")
        values.set(column(3, 2, 1))
        app.wait_for("one")
    assert hovered[-1] == 1
    assert pressed == [1]


def test_every_mark_draws():
    figure = Figure(
        [column(1, 2, 3)],
        [
            Mark("bar", 0, labels=["a", "b", "c"]),
            Mark("dot", 0, size=0),
            Mark("line", 0, curve="smooth"),
            Mark("line", 0, curve="step"),
        ],
    )
    bands = Axes(Axis("band", None, [(0.0, "first")]), Axis(domain=(0, 5)))
    with open(plot(lambda: figure, lambda width, height: bands, class_=SIZE)) as app:
        assert {"a", "b", "c", "first"} <= set(app.texts())
