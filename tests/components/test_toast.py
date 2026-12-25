import logging
import math
import threading
import time

import pytest

import nsh
from nsh.testing import open

LONG = 60.0
"""Seconds no test waits for: a toast that goes sooner was taken away."""


def app_with(*buttons):
    return lambda: nsh.view(*(nsh.button(label, on_press=press) for label, press in buttons))


def test_shows_over_the_app_and_goes_by_itself():
    # Long enough for a slow machine to see it before it goes.
    with open(app_with(("Save", lambda: nsh.toast("Saved", duration=1)))) as app:
        assert not app.shows("Saved")
        app.press("Save")
        app.wait_for("Saved")
        assert app.shows("Save")
        app.wait_gone("Saved")


def test_description_and_every_variant():
    def show(variant):
        nsh.toast(f"A {variant} toast", description=f"About {variant}", variant=variant)

    variants = ["default", "success", "warning", "destructive"]
    with open(app_with(*((v, lambda v=v: show(v)) for v in variants))) as app:
        for variant in variants:
            app.press(f"text:{variant}")
            app.wait_for(f"A {variant} toast")
            assert app.shows(f"About {variant}")


def test_the_action_runs_and_takes_the_toast_away():
    undone = []
    handler = lambda: undone.append(True)  # noqa: E731
    with open(
        app_with(("Delete", lambda: nsh.toast("Gone", action=("Undo", handler), duration=LONG)))
    ) as app:
        app.press("Delete")
        app.wait_for("Undo")
        app.press("role:button[Undo]")
        app.wait_gone("Gone")
    assert undone == [True]


def test_an_action_that_raises_is_logged_and_the_toast_still_goes(caplog):
    def fail():
        raise RuntimeError("no way back")

    with (
        caplog.at_level(logging.ERROR, logger="nsh"),
        open(
            app_with(("Delete", lambda: nsh.toast("Gone", action=("Undo", fail), duration=LONG)))
        ) as app,
    ):
        app.press("Delete")
        app.wait_for("Undo")
        app.press("role:button[Undo]")
        app.wait_gone("Gone")
    assert "no way back" in caplog.text


def test_stays_until_dismissed():
    shown = []
    with open(
        app_with(
            ("Start", lambda: shown.append(nsh.toast("Working", duration=None))),
            ("Stop", lambda: shown[0].dismiss()),
        )
    ) as app:
        app.press("Start")
        app.wait_for("Working")
        app.press("Stop")
        app.wait_gone("Working")
        app.press("Stop")  # gone already: nothing happens

        app.press("Start")
        app.wait_for("Working")
        app.press("role:button[Dismiss]")
        app.wait_gone("Working")


def test_a_swipe_takes_it_away():
    with open(
        app_with(("Show", lambda: nsh.toast("Swipe me", duration=None))), desktop=True
    ) as app:
        app.press("Show")
        app.wait_for("Swipe me")
        app.drag("Swipe me", dx=200)
        app.wait_gone("Swipe me")


def test_from_a_worker_thread():
    def work():
        nsh.toast("Imported").dismiss()  # both posted, in this order
        nsh.toast("Imported 500 rows", duration=LONG)

    with open(app_with(("Import", lambda: threading.Thread(target=work).start()))) as app:
        app.press("Import")
        app.wait_for("Imported 500 rows")


def test_follows_what_it_says():
    done = nsh.signal(1)
    with open(app_with(("Go", lambda: nsh.toast(lambda: f"{done()} of 3", duration=None)))) as app:
        app.press("Go")
        app.wait_for("1 of 3")
        done.set(2)
        app.wait_for("2 of 3")


def test_dismissing_one_from_another_thread_comes_after_showing_it():
    def press():
        made = []
        worker = threading.Thread(target=lambda: made.append(nsh.toast("Busy", duration=None)))
        worker.start()
        worker.join()  # shown: posted, and not yet run
        made[0].dismiss()
        nsh.toast("Done", duration=None)

    with open(app_with(("Go", press))) as app:
        app.press("Go")
        app.wait_for("Done")
        app.wait_gone("Busy")


def test_escape_takes_them_away_one_by_one():
    def show():
        for i in range(3):
            nsh.toast(f"Toast {i}", duration=None)

    with open(app_with(("Show", show)), desktop=True) as app:
        app.press("Show")
        app.wait_for("Toast 2")
        app.press_key("escape")
        app.press_key("escape")  # while the first one still leaves
        app.wait_gone("Toast 1")
        assert app.shows("Toast 0") and not app.shows("Toast 2")


def test_a_busy_engine_outlives_the_last_one():
    n = nsh.signal(0)
    buttons = app_with(
        ("Save", lambda: nsh.toast("Saved", duration=0.3)), ("Work", lambda: time.sleep(0.4))
    )
    with open(lambda: nsh.view(buttons, nsh.text(lambda: f"n={n()}")), desktop=True) as app:
        app.press("Save")
        app.wait_for("Saved")
        time.sleep(0.65)  # it is leaving
        app.press("Work")
        threading.Thread(target=lambda: n.set(5)).start()
        app.wait_for("n=5")


@pytest.mark.parametrize("duration", [math.inf, 1e300, 10**400])
def test_a_duration_past_counting_stays(duration):
    with open(app_with(("Show", lambda: nsh.toast("Still here", duration=duration)))) as app:
        app.press("Show")
        app.wait_for("Still here")


def test_only_the_newest_three_show():
    def show():
        for i in range(5):
            nsh.toast(f"Toast {i}", duration=None)

    with open(app_with(("Show", show))) as app:
        app.press("Show")
        app.wait_for("Toast 4")
        assert [i for i in range(5) if app.shows(f"Toast {i}")] == [2, 3, 4]


def test_each_app_has_its_own():
    with open(app_with(("Show", lambda: nsh.toast("First app", duration=None)))) as app:
        app.press("Show")
        app.wait_for("First app")
    with open(app_with(("Show", lambda: None))) as app:
        assert not app.shows("First app")


def test_does_nothing_with_no_app():
    nsh.toast("Nobody sees this").dismiss()


@pytest.mark.parametrize(
    "options", [{"variant": "info"}, {"duration": 0}, {"duration": float("nan")}]
)
def test_refuses_what_it_cannot_do(options):
    with pytest.raises(ValueError):
        nsh.toast("No", **options)
