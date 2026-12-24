"""Hot reload: the window shows the script's new root after a change."""

import builtins
import io
import json
import logging
import os
import sys
import textwrap
import time
from pathlib import Path

import pytest

import nsh
from nsh._reload import Reloader, is_app_module, show_messages
from nsh.testing import open

APP = """
import nsh
from greeting import WORD

def App():
    count = nsh.signal(0)
    return nsh.view(
        nsh.text(lambda: f"{WORD} LABEL {count()}"),
        nsh.button("+1", on_press=lambda: count.update(lambda n: n + 1)),
    )

if __name__ == "__main__":
    nsh.run(App, reload=True)
    raise SystemExit("after run")  # never reached: run hands over the root
"""


@pytest.fixture(autouse=True)
def fresh_greeting():
    # Each test's app imports its own greeting.py: drop the last one.
    sys.modules.pop("greeting", None)
    yield
    sys.modules.pop("greeting", None)


def write(path, label, word="Hello"):
    path.write_text(textwrap.dedent(APP.replace("LABEL", label)))
    (path.parent / "greeting.py").write_text(f"WORD = {word!r}\n")
    # Make each write a new modification time, even on coarse clocks.
    os.utime(path, ns=(0, os.stat(path).st_mtime_ns + 1_000_000_000))


def test_reload_shows_the_new_code(tmp_path):
    script = tmp_path / "app.py"
    write(script, "v1")
    reloader = Reloader(script)
    with open(reloader.root()) as app:
        app.wait_for("Hello v1 0")
        app.press("+1")
        app.wait_for("Hello v1 1")
        write(script, "v2", word="Hi")  # the script and a module it imports
        nsh.call_soon(reloader.reload)
        app.wait_for("Hi v2 1")  # new code; the count kept its value
        assert not app.shows("Hello v1 1")


def test_a_broken_edit_keeps_the_old_view(tmp_path, caplog):
    script = tmp_path / "app.py"
    write(script, "v1")
    reloader = Reloader(script)
    with open(reloader.root()) as app:
        app.wait_for("Hello v1 0")
        script.write_text("def App(:\n")  # a syntax error
        assert reloader.reload() is False
        assert app.shows("Hello v1 0")
    assert "Reload of app.py failed" in caplog.text


def test_the_watcher_notices_a_save(tmp_path):
    script = tmp_path / "app.py"
    write(script, "v1")
    reloader = Reloader(script)
    with open(reloader.root()) as app:
        app.wait_for("Hello v1 0")
        reloader.watch()
        try:
            write(script, "v3")
            app.wait_for("Hello v3 0", timeout=5)
        finally:
            reloader.stop()


def test_a_script_without_run_raises(tmp_path):
    script = tmp_path / "app.py"
    script.write_text("import nsh\n")
    with pytest.raises(RuntimeError, match="never called nsh.run"):
        Reloader(script)


logging.getLogger("nsh").setLevel(logging.INFO)


def test_reload_stops_the_old_components_timers(tmp_path):
    ticks = []
    source = """
import nsh
def App():
    nsh.set_interval(0.05, lambda: TICKS.append("VER"))
    return nsh.text("VER")
nsh.run(App)
"""
    script = tmp_path / "app.py"
    script.write_text(source.replace("VER", "v1"))
    # The script reads TICKS from builtins, so both versions share it.
    builtins.TICKS = ticks
    try:
        reloader = Reloader(script)
        with open(reloader.root()) as app:
            app.wait_for("v1")
            script.write_text(source.replace("VER", "v2"))
            nsh.call_soon(reloader.reload)
            app.wait_for("v2")
            before = ticks.count("v1")
            time.sleep(0.4)
            assert ticks.count("v1") == before  # the old timer ended with its component
            assert ticks.count("v2") > 0
    finally:
        del builtins.TICKS


def test_nsh_and_installed_packages_never_reload(tmp_path):
    # A script in a checkout of nsh-py has nsh under its folder, and a
    # project's .venv sits under it too: neither is the app's own code.
    nsh_file = tmp_path / "python" / "nsh" / "_element.py"
    assert not is_app_module("nsh._element", nsh_file, tmp_path)
    assert not is_app_module("nsh", tmp_path / "python" / "nsh" / "__init__.py", tmp_path)
    venv_file = (
        tmp_path / ".venv" / "lib" / "python3.14" / "site-packages" / "numpy" / "__init__.py"
    )
    assert not is_app_module("numpy", venv_file, tmp_path)
    assert is_app_module("greeting", tmp_path / "greeting.py", tmp_path)
    assert is_app_module("ui.cards", tmp_path / "ui" / "cards.py", tmp_path)
    assert not is_app_module("json", Path(json.__file__).resolve(), tmp_path)


def test_reload_next_to_nsh_keeps_drawing_elements(tmp_path):
    # The bug this guards: reloading nsh too made a second Element class,
    # and the window showed the elements' repr instead of drawing them.
    script = tmp_path / "app.py"
    write(script, "v1")
    reloader = Reloader(script)
    element_class = nsh.Element
    with open(reloader.root()) as app:
        app.wait_for("Hello v1 0")
        write(script, "v2")
        nsh.call_soon(reloader.reload)
        app.wait_for("Hello v2 0")
        assert not any(t.startswith("Element(") for t in app.texts())
    assert sys.modules["nsh"].Element is element_class
    # A script in the checkout's root has nsh under its folder.
    reloader.script = Path(nsh.__file__).resolve().parents[2] / "app.py"
    assert not any(n == "nsh" or n.startswith("nsh.") for n in reloader._local_modules())


KEEP = """
import nsh

def Row(name):
    clicks = nsh.signal(INITIAL)
    return nsh.button(lambda: f"{name}: {clicks()} LABEL", on_press=lambda: clicks.update(BUMP))

def App():
    return nsh.view(Row("a"), Row("b"))

nsh.run(App)
"""


def keep_app(path, label, initial="0", bump="lambda n: n + 1"):
    source = KEEP.replace("LABEL", label).replace("INITIAL", initial).replace("BUMP", bump)
    path.write_text(source)


def test_each_call_keeps_its_own_signal(tmp_path):
    # Two calls of the same component keep their own values, by order.
    script = tmp_path / "app.py"
    keep_app(script, "v1")
    reloader = Reloader(script)
    with open(reloader.root()) as app:
        app.press("text:a: 0 v1")
        app.press("text:b: 0 v1")
        app.press("text:b: 1 v1")
        app.wait_for("text:b: 2 v1")
        keep_app(script, "v2")
        nsh.call_soon(reloader.reload)
        app.wait_for("text:a: 1 v2")
        assert app.shows("b: 2 v2")  # shows() takes plain text


def test_a_signal_whose_type_changed_starts_over(tmp_path):
    script = tmp_path / "app.py"
    keep_app(script, "v1")
    reloader = Reloader(script)
    with open(reloader.root()) as app:
        app.press("text:a: 0 v1")
        app.wait_for("text:a: 1 v1")
        keep_app(script, "v2", initial='""', bump='lambda s: s + "x"')
        nsh.call_soon(reloader.reload)
        app.wait_for("text:a:  v2")  # the int 1 doesn't fit a str signal: fresh ""


def test_a_running_timer_keeps_running(tmp_path):
    source = """
import nsh

def Clock():
    left = nsh.signal(100)
    running = nsh.signal(False)
    def tick():
        if running.value:
            left.update(lambda s: s - 1)
    nsh.set_interval(0.02, tick)
    return nsh.view(
        nsh.text(lambda: f"LABEL {left()}"),
        nsh.button("Start", on_press=lambda: running.set(True)),
    )

nsh.run(Clock)
"""
    script = tmp_path / "app.py"
    script.write_text(source.replace("LABEL", "v1"))
    reloader = Reloader(script)

    def shown(label):
        for text in app.texts():
            if text.startswith(label + " "):
                return int(text.split()[1])
        return None

    def wait_until(check):
        for _ in range(100):
            if check():
                return
            time.sleep(0.02)
        raise AssertionError(f"never happened; on screen: {app.texts()}")

    with open(reloader.root()) as app:
        app.press("Start")
        wait_until(lambda: (shown("v1") or 100) < 95)
        script.write_text(source.replace("LABEL", "v2"))
        nsh.call_soon(reloader.reload)
        wait_until(lambda: shown("v2") is not None)
        first = shown("v2")
        assert first < 95  # kept its value, not back to 100
        wait_until(lambda: shown("v2") < first)  # and still counting down


CLASS_APP = """
import nsh

class App(nsh.Component):
    count: int = 0

    def view(self):
        return nsh.view(
            nsh.text(lambda: f"LABEL {self.count}"),
            nsh.button("+1", on_press=lambda: setattr(self, "count", self.count + 1)),
        )

nsh.run(App)
"""


def test_a_class_components_fields_keep_their_values(tmp_path):
    script = tmp_path / "app.py"
    script.write_text(textwrap.dedent(CLASS_APP.replace("LABEL", "v1")))
    reloader = Reloader(script)
    with open(reloader.root()) as app:
        app.press("+1")
        app.wait_for("v1 1")
        script.write_text(textwrap.dedent(CLASS_APP.replace("LABEL", "v2")))
        nsh.call_soon(reloader.reload)
        app.wait_for("v2 1")


@pytest.fixture
def headless_run(monkeypatch):
    """`python -m nsh.reload` with the test standing in for the window."""
    from nsh import _core
    from nsh._reload import main

    def start(script, use=lambda app: None):
        def run(root, **options):
            start.options = options
            with open(root) as app:
                use(app)

        monkeypatch.setattr(_core, "run", run)
        monkeypatch.setattr(sys, "argv", sys.argv)
        monkeypatch.setattr(sys, "path", list(sys.path))
        return main([str(script)])

    return start


def test_the_command_keeps_module_level_signals(tmp_path, headless_run):
    # The first run of the script wasn't recorded, so the first reload lost
    # the values of the signals made outside a component.
    source = """
import nsh
count = nsh.signal(0)
nsh.run(lambda: nsh.view(
    nsh.text(lambda: f"LABEL {count()}"),
    nsh.button("+1", on_press=lambda: count.update(lambda n: n + 1)),
), title="Count")
"""
    script = tmp_path / "app.py"
    script.write_text(source.replace("LABEL", "v1"))

    def use(app):
        app.press("+1")
        app.wait_for("v1 1")
        script.write_text(source.replace("LABEL", "v2"))
        os.utime(script, ns=(0, 1_000_000_000))
        app.wait_for("v2 1")

    assert headless_run(script, use) == 0
    assert headless_run.options == {"title": "Count"}


def test_the_command_takes_a_script_that_names_its_platform(tmp_path, headless_run, monkeypatch):
    # TypeError: run() got an unexpected keyword argument 'platform'
    script = tmp_path / "app.py"
    script.write_text("import nsh\nnsh.run(lambda: 'hi', platform='native')\n")
    assert headless_run(script) == 0
    assert headless_run.options == {}
    script.write_text("import nsh\nnsh.run(lambda: 'hi', platform='tui')\n")
    with pytest.raises(ValueError, match="reload=True doesn't work with platform='tui' yet"):
        headless_run(script)
    script.write_text("import nsh\nnsh.run(lambda: 'hi')\n")
    monkeypatch.setenv("NSH_PLATFORM", "web")
    with pytest.raises(ValueError, match="reload=True doesn't work with platform='web' yet"):
        headless_run(script)


def test_the_command_reports_a_script_without_run(tmp_path, headless_run, capsys):
    script = tmp_path / "app.py"
    script.write_text("import nsh\n")
    assert headless_run(script) == 2
    assert "error: app.py never called nsh.run(...)" in capsys.readouterr().err


def test_a_script_may_catch_exceptions_around_run(tmp_path):
    # `except Exception` caught what hands over the root too.
    script = tmp_path / "app.py"
    script.write_text("""
import nsh
try:
    nsh.run(lambda: nsh.text("hi"))
except Exception:
    print("the app crashed")
""")
    with open(Reloader(script).root()) as app:
        app.wait_for("hi")


@pytest.fixture
def bare_logging(monkeypatch):
    """No logging set up, as in a plain script; restored afterwards.

    Call it in the test body: pytest's own logging plugin adds its handlers
    to the root logger when the test starts, after fixtures have run."""
    nsh_logger = logging.getLogger("nsh")

    def bare():
        monkeypatch.setattr(logging.getLogger(), "handlers", [])
        monkeypatch.setattr(nsh_logger, "handlers", [])
        monkeypatch.setattr(nsh_logger, "level", logging.NOTSET)
        return nsh_logger

    return bare


def test_reload_messages_show_without_logging_set_up(bare_logging):
    nsh_logger = bare_logging()
    show_messages()
    (handler,) = nsh_logger.handlers
    assert handler.stream is sys.stderr
    handler.setStream(out := io.StringIO())
    nsh_logger.info("Reloaded app.py")
    assert out.getvalue() == "INFO nsh: Reloaded app.py\n"


def test_the_apps_own_logging_setup_wins(bare_logging):
    nsh_logger = bare_logging()
    logging.getLogger().addHandler(logging.NullHandler())
    show_messages()
    assert nsh_logger.handlers == []
