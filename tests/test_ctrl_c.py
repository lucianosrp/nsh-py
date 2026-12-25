"""Ctrl-C closes the app quietly: `nsh.run` returns, with no traceback."""

import os
import queue
import signal
import subprocess
import sys
import threading

import pytest

import nsh
from nsh import _core, _reload


def interrupted(*args, **kwargs):
    raise KeyboardInterrupt


def test_ctrl_c_returns_from_run(monkeypatch):
    monkeypatch.setattr(_core, "run", interrupted)
    assert nsh.run(lambda: None) is None


def test_ctrl_c_returns_from_a_reloading_run(monkeypatch, tmp_path):
    script = tmp_path / "app.py"
    script.write_text("import nsh\n")
    monkeypatch.setattr(_core, "run", interrupted)
    stopped = []
    monkeypatch.setattr(_reload.Reloader, "stop", lambda self: stopped.append(True))
    _reload.run_reloading(script, lambda: None)
    assert stopped == [True]  # the watcher still stops


def test_other_errors_still_raise(monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(_core, "run", broken)
    with pytest.raises(RuntimeError, match="boom"):
        nsh.run(lambda: None)


def test_ctrl_c_returns_from_a_web_run(monkeypatch, tmp_path):
    from nsh import _web

    monkeypatch.setattr(_web, "serve", interrupted)
    monkeypatch.setattr(_web, "in_browser", lambda: False)
    monkeypatch.setattr(
        sys.modules["__main__"], "__file__", str(tmp_path / "app.py"), raising=False
    )
    assert nsh.run(lambda: None, platform="web") is None


def needs_a_display(test):
    no_display = sys.platform.startswith("linux") and not (
        os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
    )
    return pytest.mark.gui(pytest.mark.skipif(no_display, reason="no display")(test))


def start(script: str) -> subprocess.Popen:
    """Run `script` in a process of its own, with a real window."""
    # Import the same nsh as this process: conftest may have put the
    # checkout's python/ on sys.path (a fetched core, not installed).
    pkg_dir = os.path.dirname(os.path.dirname(nsh.__file__))
    pythonpath = os.pathsep.join(filter(None, [pkg_dir, os.environ.get("PYTHONPATH")]))
    return subprocess.Popen(
        [sys.executable, "-c", script],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env={**os.environ, "PYTHONPATH": pythonpath},
    )


def ctrl_c(proc: subprocess.Popen) -> None:
    if sys.platform == "win32":
        # A console's Ctrl-C reaches every process in it, these tests too.
        # The script raises it itself, off the main thread, as Windows does.
        proc.stdin.write("ctrl-c\n")
        proc.stdin.flush()
    else:
        proc.send_signal(signal.SIGINT)


@needs_a_display
def test_ctrl_c_gui():
    proc = start("""
import signal, sys, threading
import nsh

def interrupt():
    sys.stdin.readline()
    signal.raise_signal(signal.SIGINT)

def App():
    nsh.set_timeout(0, lambda: print("READY", flush=True))
    return nsh.text("hi")

if sys.platform == "win32":
    threading.Thread(target=interrupt, daemon=True).start()
nsh.run(App)
print("AFTER")
""")
    try:
        lines = queue.Queue()
        threading.Thread(target=lambda: lines.put(proc.stdout.readline()), daemon=True).start()
        assert lines.get(timeout=15) == "READY\n"
        ctrl_c(proc)
        out, err = proc.communicate(timeout=10)
    finally:
        if proc.poll() is None:
            proc.kill()

    assert proc.returncode == 0, err
    assert out == "AFTER\n"
    assert "Traceback" not in err


@needs_a_display
def test_the_script_goes_on_after_the_app():
    """On Windows, NSH would end the process with the app (#104)."""
    proc = start("""
import atexit
import nsh

def App():
    nsh.set_timeout(0, nsh.quit)
    return nsh.text("hi")

atexit.register(print, "EXIT")
nsh.run(App)
print("AFTER")
""")
    try:
        out, err = proc.communicate(timeout=20)
    finally:
        if proc.poll() is None:
            proc.kill()

    assert proc.returncode == 0, err
    assert out == "AFTER\nEXIT\n"
