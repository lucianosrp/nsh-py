"""Apps running headless through nsh-testing: no window, no display."""

import logging
import pathlib
import runpy
import time

import pytest

import nsh
from nsh.testing import open

EXAMPLES = pathlib.Path(__file__).parent.parent / "examples"


def load_example(name):
    return runpy.run_path(str(EXAMPLES / f"{name}.py"))


def test_rust_hello():
    with open() as app:
        assert "Hello from Rust" in app.texts()


def test_counter_example():
    Counter = load_example("counter")["Counter"]
    with open(Counter) as app:
        assert app.shows("Count: 0")
        app.press("+1")
        app.press("id:inc")
        app.wait_for("Count: 2")
        app.press("−1")
        app.press("−1")
        app.press("−1")
        app.wait_for("Count: -1")
        assert "negative" in app.texts()


def test_poll_example():
    Poll = load_example("poll")["Poll"]
    with open(Poll) as app:
        assert app.shows("16 votes so far")
        assert app.texts().index("Python") < app.texts().index("Rust")
        for _ in range(6):
            app.press("role:button[Rust]")
        app.wait_for("22 votes so far")
        rows = app.texts()
        assert rows.index("Rust") < rows.index("Python")  # 9 votes beat 8


def test_video_example():
    App = load_example("video")["App"]
    with open(App) as app:
        assert app.shows("loading · on_end 0×")
        app.dispatch("player", "onLoad", duration=5.0, width=1280, height=720)
        app.wait_for("text:on_load 1280 × 720 · on_end 0×")
        app.dispatch("player", "onProgress", currentTime=2.5, duration=5.0)
        app.wait_for("text:on_progress 2.5 / 5.0 s")
        app.press("Play")
        app.wait_for("Pause")
        app.press("seek(0)")
        assert app.seeks("player") == [0.0]
        app.dispatch("player", "onEnd")
        app.wait_for("text:on_load 1280 × 720 · on_end 1×")


def test_monitor_example():
    Monitor = load_example("monitor")["Monitor"]
    with open(Monitor) as app:
        assert app.texts().count("40%") == 5
        for _ in range(50):  # the timer moves the load twice a second
            if app.texts().count("40%") < 5:
                break
            time.sleep(0.1)
        assert app.texts().count("40%") < 5
        assert any(t.startswith("Busiest: ") for t in app.texts())


def test_focus_example():
    Focus = load_example("focus")["Focus"]
    with open(lambda: Focus(minutes=1)) as app:
        assert app.shows("01:00")
        app.press("Start")
        app.wait_for("00:59")
        app.press("Pause")
        app.press("Reset")
        app.wait_for("01:00")


def test_tasks_example():
    Tasks = load_example("tasks")["Tasks"]
    with open(Tasks) as app:
        assert app.shows("2 left")
        app.type_text("id:new", "Water the plants\n")
        app.wait_for("Water the plants")
        app.wait_for("3 left")
        app.press("role:checkbox[Water the plants]")
        app.wait_for("2 left")


def test_kanban_example():
    Kanban = load_example("kanban")["Kanban"]
    with open(Kanban, size=(900, 560)) as app:
        assert app.shows("Buy milk") and app.texts().count("1 cards") == 3
        app.press("id:right-1")
        app.wait_for("0 cards")
        app.wait_for("2 cards")
        app.press("id:add")
        app.wait_for("Card 4")
        app.press("id:left-3")
        app.wait_for("0 cards")


def test_stopwatch_example():
    App = load_example("stopwatch")["App"]
    with open(App) as app:
        assert app.shows("Tea") and app.shows("Eggs")
        app.press("Start >> nth=0")  # only the first one runs
        app.wait_for("00:01")
        assert app.texts().count("00:00") == 1
        app.press("Pause")
        app.press("Reset >> nth=0")
        app.wait_for("text:/^00:00$/ >> nth=1")


def test_dashboard_example():
    App = load_example("dashboard")["App"]
    with open(App, size=(1400, 1000)) as app:
        assert app.shows("Recent orders") and app.shows("Today's goals")
        app.wait_for("12 orders match")
        app.press("Live orders")  # stop the stream, so counts hold still
        app.press("New order")
        app.wait_for("13 orders match")
        app.press("Customers")
        app.wait_for("text:/^Customers$/ >> nth=1")  # the header follows the sidebar


def test_tabs_example():
    App = load_example("tabs")["App"]
    with open(App) as app:
        assert app.shows("Visitors, sign-ups and conversion this week.")
        app.press("Orders")
        app.wait_for("Shipments on the way and recent deliveries.")
        app.wait_for("Selected: Orders")
        app.press("Billing")
        app.wait_for("Invoices, plans and payment methods.")


def test_radio_group_example():
    App = load_example("radio_group")["App"]
    with open(App) as app:
        assert app.shows("Selected: Medium")
        app.press("role:radio[Large]")
        app.wait_for("Selected: Large")
        app.press("Clear")
        app.wait_for("Selected: None")
        app.press("Reset")
        app.wait_for("Selected: Medium")


def test_slider_example():
    App = load_example("slider")["App"]
    with open(App) as app:
        assert app.shows("40%")
        assert app.shows("70%")
        app.press("+5")
        app.wait_for("45%")
        app.press("Mute")
        app.wait_for("0%")


def test_counter_decorators_example():
    Counter = load_example("counter_decorators")["Counter"]
    with open(Counter) as app:
        app.press("id:inc")
        app.press("id:inc")
        app.wait_for("Count: 2")
        app.press("id:reset")
        app.wait_for("Count: 0")
        app.press("id:dec")
        app.wait_for("Count: -1")
        assert app.shows("negative")


def test_bindings_update_independently():
    renders = []

    def App():
        a, b = nsh.signal(0), nsh.signal(0)

        def show_a():
            renders.append("a")
            return f"a={a()}"

        return nsh.view(
            nsh.text(show_a),
            nsh.text(lambda: f"b={b()}"),
            nsh.button("bump b", on_press=lambda: b.update(lambda n: n + 1)),
        )

    with open(App) as app:
        app.press("bump b")
        app.wait_for("b=1")
        # Only the binding that read b ran again.
        assert renders == ["a"]


def test_callable_child_region():
    def App():
        items = nsh.signal(["x"])
        return nsh.view(
            lambda: [nsh.text(f"item {i}") for i in items()],
            nsh.button("add", on_press=lambda: items.mutate(lambda xs: xs.append("y"))),
        )

    with open(App) as app:
        app.press("add")
        app.wait_for("item y")
        assert app.texts()[:2] == ["item x", "item y"]


def test_handler_exception_is_logged_and_app_survives(caplog):
    def App():
        count = nsh.signal(0)

        def boom():
            raise ValueError("handler failed")

        return nsh.view(
            nsh.text(lambda: f"n={count()}"),
            nsh.button("boom", on_press=boom),
            nsh.button("inc", on_press=lambda: count.update(lambda n: n + 1)),
        )

    with caplog.at_level(logging.ERROR, logger="nsh"), open(App) as app:
        app.press("boom")
        app.press("inc")
        app.wait_for("n=1")
    errors = [r for r in caplog.records if r.exc_info]
    assert len(errors) == 1
    assert isinstance(errors[0].exc_info[1], ValueError)


def test_root_exception_shows_error_page(caplog):
    def App():
        raise RuntimeError("no view")

    with caplog.at_level(logging.ERROR, logger="nsh"), open(App) as app:
        assert app.shows("The app's root raised an exception")
    assert "no view" in caplog.text


def test_wait_for_timeout():
    with open(lambda: nsh.text("here")) as app:
        with pytest.raises(TimeoutError):
            app.wait_for("not here", timeout=0.2)


SHARED = nsh.signal(0)


def shared_app():
    return nsh.view(
        nsh.text(lambda: f"shared={SHARED()}"),
        nsh.button("inc", on_press=lambda: SHARED.update(lambda n: n + 1)),
    )


@pytest.mark.parametrize("run", [1, 2])
def test_module_level_signal_across_apps(run):
    # Each app has its own engine thread and reactive graph; the signal's
    # NSH trigger from the first must not leak into the second.
    with open(shared_app) as app:
        before = SHARED.peek()
        app.press("inc")
        app.wait_for(f"shared={before + 1}")


def test_decorators_and_computed_in_the_engine():
    def App():
        count = nsh.signal(0)

        @nsh.computed
        def parity():
            return "even" if count() % 2 == 0 else "odd"

        @count.updater
        def increment(n):
            return n + 1

        def add_two():
            count.value += 2

        return nsh.view(
            nsh.text(count.map(lambda n: f"n={n}")),
            nsh.text(parity),
            nsh.button("inc", on_press=increment),
            nsh.button("two", on_press=add_two),
            nsh.button("reset", on_press=count.setter(0)),
        )

    with open(App) as app:
        assert app.shows("n=0") and app.shows("even")
        app.press("inc")
        app.wait_for("n=1")
        assert app.shows("odd")
        app.press("two")
        app.wait_for("n=3")
        assert app.shows("odd")
        app.press("reset")
        app.wait_for("n=0")
        assert app.shows("even")


def test_failing_computed_recovers_when_its_source_changes(caplog):
    def App():
        n = nsh.signal(0)
        inverse = nsh.computed(lambda: f"inverse={1 / n()}")
        return nsh.view(nsh.text(inverse), nsh.button("one", on_press=n.setter(1)))

    with caplog.at_level(logging.ERROR, logger="nsh"), open(App) as app:
        assert "ZeroDivisionError" in caplog.text
        app.press("one")
        app.wait_for("inverse=1.0")


def test_dataframe_example():
    pytest.importorskip("pandas")
    App = load_example("dataframe")["App"]

    def summary(app):
        return next(t for t in app.texts() if t.endswith(tuple("0123456789")) and "sales," in t)

    with open(App) as app:
        assert summary(app).startswith("8 sales,")
        app.press("Add a sale")
        app.press("Sort by units")  # handlers run in order, so this sees 9 rows
        assert summary(app).startswith("9 sales,")
        texts = app.texts()
        units = [
            int(texts[i + 2])
            for i, t in enumerate(texts)
            if t in {"North", "South", "East", "West"}
        ]
        assert units == sorted(units, reverse=True) and len(units) == 9


def test_form_example():
    Form = load_example("form")["Form"]
    with open(Form) as app:
        app.type_text("label:Name", "Ada")
        app.wait_for("Hello, Ada")
        app.type_text("label:Email", "ada@example.org")
        app.type_text("label:Password", "s3cret")
        app.type_text("id:email", "\n")
        app.wait_for("Welcome, Ada! We'll write to ada@example.org.")
        assert app.value("id:name") == ""
        assert app.value("id:email") == ""
        assert app.value("id:password") == ""
        app.type_text("id:name", "Bo")
        app.press("id:send")  # no email: nothing is sent
        app.wait_for("Hello, Bo")
        assert app.shows("Welcome, Ada! We'll write to ada@example.org.")


def test_settings_example():
    Settings = load_example("settings")["SettingsPage"]
    with open(Settings) as app:
        assert app.shows("Not saved yet")
        app.type_text("id:email", "test@example.com")
        app.type_text("id:username", "johnsmith")
        assert app.value("id:email") == "test@example.com"
        app.press("id:toggle1")
        app.press("id:toggle3")
        app.press("id:checkbox1")  # on
        app.press("id:checkbox2")  # on by default: now off

        # The dangerous setting stays locked until the danger zone unlocks it.
        with pytest.raises(RuntimeError, match="is disabled"):
            app.press("id:checkbox3")
        app.press("Enable dangerous setting")
        app.wait_for("Disable dangerous setting")
        app.press("id:checkbox3")

        app.press("id:difficulty")
        app.press("role:option[Hard]")

        app.press("id:savebutton")
        app.wait_for("Saved johnsmith on Hard: 2 of 3 settings, 2 of 3 options")

        app.press("id:togglebutton")  # locks it again
        app.wait_for("Enable dangerous setting")
        with pytest.raises(RuntimeError, match="is disabled"):
            app.press("id:checkbox3")

        app.press("id:deletebutton")
        app.wait_for("Account deleted")
        assert app.value("id:email") == ""
        assert app.value("id:username") == ""
        app.press("id:quitbutton")  # headless has no app to end: it only has to get there


def test_press_key_goes_where_the_focus_is():
    pressed = []
    app = nsh.view(
        nsh.button("One", on_press=lambda: pressed.append(1)),
        nsh.button("Two", on_press=lambda: pressed.append(2)),
    )
    with open(app, desktop=True) as app:
        app.press_key("tab")
        app.press_key("tab")
        app.press_key("enter")
        assert pressed == [2]


def test_hover_needs_a_mouse():
    with open(lambda: nsh.text("Hi"), desktop=True) as app:
        app.hover("Hi")
    with open(lambda: nsh.text("Hi")) as app, pytest.raises(RuntimeError):
        app.hover("Hi")


def test_wait_gone():
    shown = nsh.signal(True)
    with open(lambda: nsh.view(lambda: "Here" if shown() else None)) as app:
        with pytest.raises(TimeoutError):
            app.wait_gone("Here", timeout=0.05)
        shown.set(False)
        app.wait_gone("Here")
        assert app.texts() == []


def test_actions_see_what_the_test_just_set():
    more, pressed = nsh.signal(False), []

    def late():
        if not more():
            return None
        time.sleep(0.1)  # on the engine thread: a machine that is busy
        return nsh.button("More", on_press=lambda: pressed.append(True))

    with open(lambda: nsh.view(late)) as app:
        more.set(True)
        app.press("More")
    assert pressed == [True]


def test_actions_reach_an_app_that_never_rests():
    ticks, pressed_at = nsh.signal(0), []

    def App():
        timer = nsh.set_interval(0.01, lambda: ticks.update(lambda n: n + 1))

        def stop():
            pressed_at.append(time.perf_counter())
            timer.cancel()

        return nsh.view(nsh.text(lambda: f"{ticks()} ticks"), nsh.button("Stop", on_press=stop))

    with open(App) as app:
        start = time.perf_counter()
        app.press("Stop")
    assert pressed_at[0] - start < 1  # it waited 2 s for the app to rest
