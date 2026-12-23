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
from nsh import _reload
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


def test_new_code_that_raises_keeps_the_old_view(tmp_path, caplog):
    # The script runs, but its component raises: the window went blank.
    source = """
import nsh
total = nsh.signal(0)

def App():
    count = nsh.signal(0)
    nsh.set_interval(0.02, lambda: TICKS.append("LABEL"))
    BODY
    def add():
        count.update(lambda n: n + 1)
        total.update(lambda n: n + 1)
    return nsh.view(
        nsh.text(lambda: f"LABEL {count()} of {total()}"), nsh.button("+1", on_press=add)
    )

nsh.run(App)
"""

    def write_app(label, body="pass"):
        script.write_text(source.replace("LABEL", label).replace("BODY", body))

    script = tmp_path / "app.py"
    write_app("v1")
    builtins.TICKS = ticks = []
    try:
        reloader = Reloader(script)
        with open(reloader.root()) as app:
            app.press("+1")
            app.wait_for("v1 1 of 1")
            write_app("v2", body="oops")
            nsh.call_soon(reloader.reload)
            deadline = time.monotonic() + 5
            while "failed to show" not in caplog.text and time.monotonic() < deadline:
                time.sleep(0.02)
            time.sleep(0.1)
            app.wait_for("v1 1 of 1")
            app.press("+1")  # the old view still works
            app.wait_for("v1 2 of 2")
            before = ticks.count("v2")
            time.sleep(0.2)
            assert ticks.count("v2") == before  # the new code's timer has ended
            write_app("v3")
            nsh.call_soon(reloader.reload)
            app.wait_for("v3 2 of 2")
    finally:
        del builtins.TICKS


def test_a_signal_read_in_the_root_does_not_make_it_again(tmp_path):
    # As without reload: a plain read is read once. It made the root again
    # on each change, with new signals.
    script = tmp_path / "app.py"
    script.write_text("""
import nsh

def App():
    count = nsh.signal(0)
    return nsh.view(
        nsh.text(f"once {count()}"),
        nsh.text(lambda: f"now {count()}"),
        nsh.button("+1", on_press=lambda: count.update(lambda n: n + 1)),
    )

nsh.run(App)
""")
    with open(Reloader(script).root()) as app:
        app.press("+1")
        app.press("+1")
        app.wait_for("now 2")
        assert app.shows("once 0")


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


def save(path, source):
    """Write `source` in one step, with a new modification time even on
    coarse clocks, so the watcher sees one change."""
    draft = path.with_suffix(".draft")
    draft.write_text(source)
    save.time = getattr(save, "time", 0) + 1_000_000_000
    os.utime(draft, ns=(0, save.time))
    draft.replace(path)


def wait_until(check, what):
    for _ in range(250):
        if check():
            return
        time.sleep(0.02)
    raise AssertionError(f"never happened: {what}")


@pytest.mark.parametrize("app_imports_it", ["from the start", "since the edit"])
def test_the_watcher_notices_a_fixed_typo_in_a_module(
    tmp_path, caplog, monkeypatch, app_imports_it
):
    # A module that failed to import isn't in sys.modules: it was no longer
    # watched, so fixing it changed nothing until the script was saved too.
    monkeypatch.setattr(_reload, "POLL_SECONDS", 0.02)
    script, module = tmp_path / "app.py", tmp_path / "greeting.py"
    app_source = "import nsh\nfrom greeting import WORD\nnsh.run(lambda: nsh.text(WORD))\n"
    save(module, "WORD = 'Hello'\n")
    if app_imports_it == "from the start":
        save(script, app_source)
    else:
        save(script, "import nsh\nnsh.run(lambda: nsh.text('Hello'))\n")
    reloader = Reloader(script)
    with open(reloader.root()) as app:
        app.wait_for("Hello")
        reloader.watch()
        try:
            save(module, "WORD = 'Hi\n")
            save(script, app_source)
            wait_until(lambda: "SyntaxError" in caplog.text, "the reload that fails")
            time.sleep(0.5)  # a few looks at the files, all as they were
            save(module, "WORD = 'Hi'\n")
            app.wait_for("Hi", timeout=5)
        finally:
            reloader.stop()


def test_a_slow_import_reloads_once(tmp_path, monkeypatch):
    # While the first module runs, the second isn't in sys.modules yet. The
    # watcher took that for a change and reloaded, again and again.
    monkeypatch.setattr(_reload, "POLL_SECONDS", 0.02)
    monkeypatch.setattr(builtins, "RUNS", runs := [], raising=False)
    save(tmp_path / "slow_part.py", "import time\ntime.sleep(0.15)\n")
    save(tmp_path / "greeting.py", "WORD = 'Hello'\n")
    source = """
import nsh
import slow_part
from greeting import WORD
RUNS.append(1)
nsh.run(lambda: nsh.text(WORD + " LABEL"))
"""
    script = tmp_path / "app.py"
    save(script, source.replace("LABEL", "v1"))
    reloader = Reloader(script)
    with open(reloader.root()) as app:
        app.wait_for("Hello v1")
        reloader.watch()
        try:
            save(script, source.replace("LABEL", "v2"))
            app.wait_for("Hello v2", timeout=5)
            time.sleep(0.6)
        finally:
            reloader.stop()
            sys.modules.pop("slow_part", None)
    assert len(runs) == 2  # the first run, and one for the save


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


def test_controls_keep_their_values_apart(tmp_path):
    def write(*controls):
        script.write_text(
            f"import nsh\ndef App():\n    return nsh.view({', '.join(controls)})\nnsh.run(App)\n"
        )

    agree, more = 'nsh.checkbox("Agree")', 'nsh.popover(nsh.button("More"), "Panel")'
    script = tmp_path / "app.py"
    write(agree)
    reloader = Reloader(script)
    with open(reloader.root(), desktop=True) as app:
        app.press("Agree")
        write(more, agree)  # both keep a bool
        nsh.call_soon(reloader.reload)
        app.wait_for("More")
        assert not app.shows("Panel")
        assert app.shows("✓")
