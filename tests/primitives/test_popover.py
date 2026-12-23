"""The popover: a panel its trigger opens and closes."""

import pytest

import nsh
from nsh.testing import open


def test_the_trigger_opens_and_closes_it():
    changes = []
    made = nsh.popover(
        nsh.button("Filters"), nsh.text("Status"), on_open_change=changes.append, test_id="panel"
    )
    with open(made, desktop=True) as app:
        assert app.texts() == ["Filters"]
        app.press("Filters")
        assert app.texts() == ["Filters", "Status"]
        app.press("Filters")
        app.wait_gone("Status")
    assert changes == [True, False]


def test_a_signal_opens_and_closes_it_from_code():
    is_open = nsh.signal(False)
    done = nsh.button("Done", on_press=lambda: is_open.set(False))
    with open(nsh.popover(nsh.button("Rename"), done, open=is_open), desktop=True) as app:
        app.press("Rename")
        assert is_open.peek() is True
        app.press("Done")
        app.wait_gone("Done")
        is_open.set(True)
        app.wait_for("Done")
        app.press_key("Escape")
        app.wait_gone("Done")
        assert is_open.peek() is False


def test_its_children_are_made_on_each_opening():
    made = []

    def count():
        made.append(None)
        return f"Opened {len(made)}"

    with open(nsh.popover(nsh.button("More"), nsh.text(count)), desktop=True) as app:
        assert not made
        app.press("More")
        assert app.shows("Opened 1")
        app.press("More")
        app.wait_gone("Opened 1")
        app.press("More")
        assert app.shows("Opened 2")


def test_a_controlled_one_asks_the_app():
    asked = []
    made = nsh.popover(
        nsh.button("More"), "Inside", open=lambda: False, on_open_change=asked.append
    )
    with open(made, desktop=True) as app:
        app.press("More")
        assert asked == [True] and not app.shows("Inside")
    with open(nsh.popover(nsh.button("More"), "Inside", open=True), desktop=True) as app:
        assert app.shows("Inside")


def test_mistakes():
    with pytest.raises(ValueError, match="placement must be one of"):
        nsh.popover(nsh.button("a"), placement="under")
    with pytest.raises(ValueError, match="align must be one of"):
        nsh.popover(nsh.button("a"), align="middle")
