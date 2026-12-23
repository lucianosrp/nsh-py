"""Type stubs for the Rust extension (src/). Keep in step with src/lib.rs."""

from collections.abc import Callable
from typing import Any

__version__: str

def run(
    root: Callable[[], Any] | Any = None,
    *,
    title: str = "nsh",
    size: tuple[int, int] = (480, 640),
    app_id: str = "dev.nsh_py.app",
) -> None:
    """Run the app until its window closes (src/app.rs)."""

def run_tui(root: Callable[[], Any] | Any = None, *, mouse: bool = True) -> None:
    """Run `root` in the terminal until it quits (src/tui.rs)."""

def in_engine() -> bool:
    """Whether Python code running now was called by the engine."""

def notify_all(triggers: list[Trigger]) -> None:
    """Notify triggers together, so what reads several runs once (src/signal.rs)."""

def element_kinds() -> list[str]:
    """The element kinds this build knows (src/elements/mod.rs)."""

def text_width(texts: list[str], size: float) -> float:
    """The width of the widest text at a font size, in points (src/elements/plot.rs)."""

def call_soon(func: Callable[..., Any], args: tuple[Any, ...] = ()) -> None:
    """Run `func(*args)` on the engine thread, soon; right away with no app (src/queue.rs)."""

def app_active() -> bool:
    """Whether an app is starting or running: posted jobs will run (src/queue.rs)."""

def pivot(
    x: bytes, ys: list[bytes], agg: str, by: bytes | None = None, groups: int = 0
) -> tuple[bytes, list[bytes]]:
    """Rows grouped by `x`, and by the group numbers `by` (src/kernels.rs)."""

def stack(ys: list[bytes]) -> list[bytes]:
    """The columns piled up (src/kernels.rs)."""

def up_and_down(ys: list[bytes]) -> tuple[list[bytes], list[bytes], bytes] | None:
    """The columns from 0 up, those below 0, and the way back between; None: none is below."""

def extent(ys: list[bytes]) -> tuple[float, float, bool] | None:
    """The smallest and largest finite values, and whether all are whole (src/kernels.rs)."""

def decimate(ys: list[bytes], buckets: int) -> bytes | None:
    """The rows (uint32) a line keeps its look with; None: all (src/kernels.rs)."""

def thin(x: bytes, y: bytes, group: bytes, limit: int) -> bytes | None:
    """The rows (uint32) a cloud of points keeps its look with (src/kernels.rs)."""

def gather(ys: list[bytes], rows: bytes) -> list[bytes]:
    """The values of `rows` (uint32) of each column (src/kernels.rs)."""

def alert_dialog(
    title: str,
    description: str | None,
    actions: list[tuple[str, str, str]],
    on_result: Callable[[str | None], Any] | None = None,
) -> None:
    """Show the native alert dialog and report its chosen action (src/alert_dialog.rs)."""

def toast_show(
    id: int,  # noqa: A002
    children: Callable[[], Any],
    *,
    label: str | Callable[[], str],
    seconds: float | None,
    classes: dict[str, str],
) -> None:
    """Show a toast; posted from other threads, nothing with no app (src/toast.rs)."""

def toast_dismiss(id: int) -> None:  # noqa: A002
    """Take a toast away, if it is still there (src/toast.rs)."""

def quit() -> None:  # noqa: A001
    """Quit the app; posted from other threads, nothing with no app (src/window.rs)."""

def current_window() -> Window:
    """The window the tree renders in; engine thread only (src/window.rs)."""

class Window:
    """A handle on one of the app's windows (src/window.rs)."""

    @property
    def id(self) -> str: ...
    @property
    def is_main(self) -> bool: ...
    def close(self) -> None: ...
    def hide(self) -> None: ...
    def show(self) -> None: ...
    def focus(self) -> None: ...
    def minimize(self) -> None: ...

class Effect:
    """An NSH effect running a Python function (src/schedule.rs). Engine thread only."""

    def __init__(self, func: Callable[[], Any]) -> None: ...
    def dispose(self) -> None: ...

class Timer:
    """A timer, started with `arm()` on the engine thread (src/schedule.rs)."""

    def __init__(
        self, func: Callable[..., Any], args: tuple[Any, ...], seconds: float, repeat: bool
    ) -> None: ...
    def arm(self) -> None: ...
    def cancel(self) -> None: ...
    @property
    def cancelled(self) -> bool: ...

class Trigger:
    """The NSH signal behind a Python signal (src/signal.rs)."""

    def __init__(self) -> None: ...
    def track(self) -> None: ...
    def notify(self) -> bool: ...

class VideoRef:
    """The NSH element ref of a built video, for `seek` (src/elements/video.rs)."""

    def __init__(self) -> None: ...
    def seek(self, seconds: float) -> None: ...

class Headless:
    """A headless app for tests (src/headless.rs); use nsh.testing."""

    def __init__(
        self,
        root: Callable[[], Any] | Any = None,
        *,
        size: tuple[float, float] = (390.0, 844.0),
        desktop: bool = False,
    ) -> None: ...
    def press(self, selector: str) -> None: ...
    def wait_for(self, selector: str, timeout: float = 5.0) -> None: ...
    def wait_gone(self, selector: str, timeout: float = 5.0) -> None: ...
    def type_text(self, selector: str, text: str) -> None: ...
    def value(self, selector: str) -> str | None: ...
    def texts(self) -> list[str]: ...
    def shows(self, text: str) -> bool: ...
    def scroll(self, selector: str, distance: float) -> None: ...
    def hover(self, selector: str) -> None: ...
    def drag(self, selector: str, dx: float, dy: float) -> None: ...
    def press_key(self, keys: str) -> None: ...
    def dispatch(
        self, test_id: str, event: str, data: dict[str, float | bool | str] | None = None
    ) -> None: ...
    def seeks(self, test_id: str) -> list[float]: ...
    def window_state(self, window_id: str = "main") -> tuple[bool, bool, bool] | None: ...
    def close(self) -> None: ...
