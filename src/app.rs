//! `nsh.run()`: opens a window on the platform's main loop.
//!
//! The calling thread (Python's main thread) runs the GTK/AppKit/Win32 loop
//! with the GIL released; the app's code runs on the "nsh-engine" thread
//! (see `docs/architecture.md`).

use std::{rc::Rc, sync::Mutex};

use nsh_core::{element::desktop, prelude::*};
use pyo3::prelude::*;

#[cfg(target_os = "linux")]
use nsh_platform_linux as platform;
#[cfg(target_os = "macos")]
use nsh_platform_macos as platform;
#[cfg(target_os = "windows")]
use nsh_platform_windows as platform;

/// What the window shows: a component written in Rust (for the spike and
/// smoke tests) or a Python factory.
pub(crate) enum RootKind {
    /// `nsh.run(None)`: the built-in Rust hello component.
    Hello,
    /// A Python component: a callable returning elements, or elements.
    Python(Py<PyAny>),
}

/// The root of the app being run. One app per process: `run_app` owns the
/// main loop until the window closes.
pub(crate) static ROOT: Mutex<Option<RootKind>> = Mutex::new(None);

/// The main window's title and content size, from `nsh.run` (headless and
/// web runs leave them to NSH).
static MAIN_WINDOW: Mutex<Option<(String, (i32, i32))>> = Mutex::new(None);

/// A component written in Rust, to check the platform works at all.
pub(crate) struct Hello;

impl Component for Hello {
    type Props = ();
    type Event = NoEvent;

    fn view(_: (), _cx: Scope<NoEvent>) -> impl IntoElement {
        view()
            .app_class(Some(SharedString::from(
                "flex-1 items-center justify-center gap-2 p-8 bg-background",
            )))
            .child(text("Hello from Rust").app_class(Some(SharedString::from(
                "text-3xl font-bold text-foreground",
            ))))
            .child(
                text(format!("nsh-py {}", env!("CARGO_PKG_VERSION")))
                    .app_class(Some(SharedString::from("text-muted-foreground"))),
            )
    }
}

/// The root component: the stored root, made on the engine thread.
pub(crate) struct AppRoot;

impl Component for AppRoot {
    type Props = ();
    type Event = NoEvent;

    fn view(_: (), cx: Scope<NoEvent>) -> impl IntoElement {
        // Before the app's own code runs: it may post jobs from other threads.
        crate::queue::install();
        // `nsh.run` returns when the window closes, on macOS too (NSH's
        // default keeps a macOS app running with no window).
        desktop::set_quit_mode(nsh_core::desktop::QuitMode::LastWindowClosed);
        let kind = ROOT.lock().unwrap_or_else(|e| e.into_inner()).take();
        let main = MAIN_WINDOW.lock().unwrap_or_else(|e| e.into_inner()).take();
        // Since NSH 0.7 a Rust desktop root shows nothing until it declares
        // a window; off the desktops (web, phones, the terminal) the window
        // shows its content in the app's one surface. Its content is made
        // each time it opens.
        let mut window = desktop::window().id("main");
        if let Some((title, (width, height))) = main {
            window = window
                .title(title)
                .default_size(size(px(width as f32), px(height as f32)));
        }
        let content: Rc<dyn Fn() -> AnyElement> = match kind {
            Some(RootKind::Hello) | None => Rc::new(move || Hello::view((), cx).into_element()),
            Some(RootKind::Python(root)) => {
                Rc::new(move || python_root(Python::attach(|py| root.clone_ref(py))))
            }
        };
        window.content(move || content())
    }
}

/// The window's content made by Python root `root`; an error message if
/// it raised (the exception is logged).
fn python_root(root: Py<PyAny>) -> AnyElement {
    let made = crate::bridge::call(|py| {
        let root = root.bind(py);
        let tree = if root.is_callable() {
            root.call0()?
        } else {
            root.clone()
        };
        crate::tree::children(py, &tree)
    });
    // Text inherits `text-foreground`, so text with no colour of its own
    // follows the theme instead of staying black on a dark background.
    let page = view().app_class(Some(SharedString::from(
        "flex-1 bg-background text-foreground",
    )));
    match made {
        Some(children) => page
            .child(children)
            .child(crate::toast::layer())
            .into_element(),
        None => {
            page.app_class(Some(SharedString::from("flex-1 bg-background p-8 gap-2")))
                .child(text("The app's root raised an exception").app_class(Some(
                    SharedString::from("text-xl font-bold text-destructive"),
                )))
                .child(
                    text("See the log for the traceback.")
                        .app_class(Some(SharedString::from("text-muted-foreground"))),
                )
                .into_element()
        }
    }
}

/// Stores the root the next engine shows: Python's `root`, or the Rust
/// hello component for `None`.
pub(crate) fn set_root(root: Option<Py<PyAny>>) {
    let kind = match root {
        None => RootKind::Hello,
        Some(root) => RootKind::Python(root),
    };
    *ROOT.lock().unwrap_or_else(|e| e.into_inner()) = Some(kind);
}

/// The app's root: [`AppRoot`] with nsh-base's default theme.
pub(crate) fn app_root() -> nsh_core::element::Root {
    nsh_core::element::Root::of::<AppRoot>().tokens(nsh_base::Theme::default().into_tokens())
}

/// Runs the app until its window closes. Raises `KeyboardInterrupt` if
/// Ctrl-C stopped it (`nsh.run` turns that into a quiet return).
#[cfg(not(target_os = "emscripten"))]
#[pyfunction]
#[pyo3(signature = (root=None, *, title="nsh".to_owned(), size=(480, 640), app_id="dev.nsh_py.app".to_owned()))]
pub(crate) fn run(
    py: Python<'_>,
    root: Option<Py<PyAny>>,
    title: String,
    size: (i32, i32),
    app_id: String,
) -> PyResult<()> {
    set_root(root);
    *MAIN_WINDOW.lock().unwrap_or_else(|e| e.into_inner()) = Some((title.clone(), size));
    crate::queue::begin();

    let interrupted = py.detach(move || {
        platform::set_ui_sets(vec![nsh_base::registry()]);
        let watcher = interrupt::install();
        let _ = platform::run_app(
            platform::AppSource::Rust(app_root().app_id(app_id.clone())),
            platform::AppOptions {
                title,
                size,
                app_id,
                ..Default::default()
            },
        );
        let interrupted = interrupt::finish(watcher);
        crate::queue::end();
        interrupted
    });
    match interrupted {
        Some(err) => Err(err),
        None => Ok(()),
    }
}

/// On the web (Pyodide), the page drives the app: `run` registers the
/// root with nsh-platform-web and returns; `nsh.js` then calls
/// `nsh_start_rust` and pumps the engine on the page's main thread.
#[cfg(target_os = "emscripten")]
#[pyfunction]
#[pyo3(signature = (root=None, *, title="nsh".to_owned(), size=(480, 640), app_id="dev.nsh_py.app".to_owned()))]
pub(crate) fn run(
    root: Option<Py<PyAny>>,
    title: String,
    size: (i32, i32),
    app_id: String,
) -> PyResult<()> {
    let _ = (title, size);
    set_root(root);
    // There are no other threads, but jobs posted before the page starts
    // the app (`nsh.call_soon`, `set_timeout` at import) wait for its pump.
    crate::queue::begin();
    nsh_platform_web::set_ui_sets(vec![nsh_base::registry()]);
    nsh_platform_web::set_root(move || app_root().app_id(app_id.clone()));
    Ok(())
}

/// Ctrl-C: Python's SIGINT handler only sets a flag, which
/// `check_signals` turns into `KeyboardInterrupt` on the main thread. The
/// main thread is in the platform's loop, so a timer on that loop checks
/// it and quits the app.
#[cfg(target_os = "linux")]
mod interrupt {
    use std::{cell::RefCell, rc::Rc, time::Duration};

    use nsh_platform_linux::gtk4::{gio, glib, prelude::*};
    use pyo3::prelude::*;

    pub(super) struct Watcher {
        source: Option<glib::SourceId>,
        error: Rc<RefCell<Option<PyErr>>>,
    }

    pub(super) fn install() -> Watcher {
        let error: Rc<RefCell<Option<PyErr>>> = Rc::default();
        let seen = error.clone();
        let source = glib::timeout_add_local(Duration::from_millis(100), move || {
            let result = Python::attach(|py| py.check_signals());
            match result {
                Ok(()) => glib::ControlFlow::Continue,
                Err(err) => {
                    *seen.borrow_mut() = Some(err);
                    if let Some(app) = gio::Application::default() {
                        app.quit();
                    }
                    glib::ControlFlow::Break
                }
            }
        });
        Watcher {
            source: Some(source),
            error,
        }
    }

    pub(super) fn finish(mut watcher: Watcher) -> Option<PyErr> {
        let error = watcher.error.borrow_mut().take();
        if error.is_none()
            && let Some(source) = watcher.source.take()
        {
            source.remove();
        }
        error
    }
}

/// The same on macOS: an `NSTimer` on the main run loop checks, and
/// `quit_app` makes `run_app` return (AppKit's `terminate:` would end the
/// process before Python could raise).
#[cfg(target_os = "macos")]
mod interrupt {
    use std::{cell::RefCell, ptr::NonNull, rc::Rc};

    use block2::RcBlock;
    use nsh_platform_macos::{objc2::rc::Retained, objc2_foundation::NSTimer};
    use pyo3::prelude::*;

    pub(super) struct Watcher {
        timer: Retained<NSTimer>,
        error: Rc<RefCell<Option<PyErr>>>,
    }

    pub(super) fn install() -> Watcher {
        let error: Rc<RefCell<Option<PyErr>>> = Rc::default();
        let seen = error.clone();
        let block = RcBlock::new(move |timer: NonNull<NSTimer>| {
            if let Err(err) = Python::attach(|py| py.check_signals()) {
                *seen.borrow_mut() = Some(err);
                // SAFETY: AppKit passes the live timer that is firing.
                unsafe { timer.as_ref() }.invalidate();
                nsh_platform_macos::quit_app();
            }
        });
        // SAFETY: called on the main thread (run's caller), whose run loop
        // run_app runs; the timer keeps its own copy of the block.
        let timer =
            unsafe { NSTimer::scheduledTimerWithTimeInterval_repeats_block(0.1, true, &block) };
        Watcher { timer, error }
    }

    pub(super) fn finish(watcher: Watcher) -> Option<PyErr> {
        watcher.timer.invalidate();
        watcher.error.borrow_mut().take()
    }
}

/// Ctrl-C on Windows: not wired yet.
#[cfg(target_os = "windows")]
mod interrupt {
    use pyo3::prelude::*;

    pub(super) struct Watcher;

    pub(super) fn install() -> Watcher {
        Watcher
    }

    pub(super) fn finish(_: Watcher) -> Option<PyErr> {
        None
    }
}
