//! `nsh.run()` on Windows: Ctrl-C, and returning once the app has ended.
//!
//! NSH's `run_app` runs the window on a thread of its own and blocks its
//! caller, then ends the process (`std::process::exit`) as soon as the app
//! has ended. Called on Python's main thread, as on the other platforms,
//! that thread could neither see Ctrl-C nor get back to the script. So a
//! helper thread calls it here, while the main thread waits and checks for
//! Ctrl-C.
//!
//! To come back instead of ending the process, the app's options carry an
//! [`End`]. NSH's window thread drops them as the last thing it does: the
//! windows are closed, the engine thread has been joined and storage is
//! written. `End` then tells the main thread and never lets that thread go
//! on, so `run_app` doesn't get to end the process. NSH leaves its window
//! thread waiting like that too, since the graphics devices it owns must
//! not be released as it exits (see `run_app`'s documentation). Python
//! ends the process, when the script is done.

use std::{
    rc::Rc,
    sync::mpsc,
    thread,
    time::{Duration, Instant},
};

use nsh_core::element::desktop;
use nsh_platform_windows::{
    AppOptions, AppSource, ComponentContext, Components, NativeComponent, set_ui_sets,
};
use pyo3::prelude::*;

use crate::{app::app_root, queue};

/// How often the main thread checks for Ctrl-C.
const CHECK: Duration = Duration::from_millis(100);

/// How long the app gets to close after Ctrl-C. App code that never comes
/// back (an endless loop in a handler) must not keep the terminal.
const GRACE: Duration = Duration::from_secs(3);

/// Runs the app until it ends, on threads of its own. Called on the main
/// thread with the GIL released. Raises `KeyboardInterrupt` if Ctrl-C
/// stopped it.
pub(crate) fn run_app(title: String, size: (i32, i32), app_id: String) -> PyResult<()> {
    let (end, ended) = mpsc::channel();
    let end = End {
        ended: end,
        pumps: queue::pumps(),
    };
    let app = thread::Builder::new()
        .name("nsh-run".into())
        .spawn(move || run_nsh(end, title, size, app_id))?;
    let mut interrupted: Option<(PyErr, Instant)> = None;
    loop {
        match ended.recv_timeout(CHECK) {
            Ok(()) => break,
            // The app didn't start or broke: NSH ends the process.
            Err(mpsc::RecvTimeoutError::Disconnected) => {
                let _ = app.join();
                break;
            }
            Err(mpsc::RecvTimeoutError::Timeout) => {}
        }
        let signal = Python::attach(|py| py.check_signals());
        match (&interrupted, signal) {
            (None, Ok(())) => {}
            (None, Err(err)) => {
                interrupted = Some((err, Instant::now()));
                queue::on_engine(desktop::quit);
            }
            // Ctrl-C again, or the app doesn't close: leave it behind.
            (Some(_), Err(_)) => break,
            (Some((_, since)), Ok(())) if since.elapsed() > GRACE => break,
            (Some(_), Ok(())) => {}
        }
    }
    match interrupted {
        Some((err, _)) => Err(err),
        None => Ok(()),
    }
}

/// NSH's `run_app`, on the helper thread. It only returns if there is no
/// window thread to run the app on.
fn run_nsh(end: End, title: String, size: (i32, i32), app_id: String) {
    // What the options can carry that is dropped with them: a native
    // component. No app can ask for it by this name, so it is never made.
    let components = Components::default();
    components.register(
        "nsh-py/end",
        Rc::new(move |_: ComponentContext| -> Box<dyn NativeComponent> {
            let _ = &end;
            unreachable!("nsh-py/end is not a component")
        }),
    );
    set_ui_sets(vec![nsh_base::registry()]);
    let _ = nsh_platform_windows::run_app(
        AppSource::Rust(app_root().app_id(app_id.clone())),
        AppOptions {
            title,
            size,
            app_id,
            components,
            ..Default::default()
        },
    );
}

/// Dropped by NSH's window thread when the app has ended.
struct End {
    ended: mpsc::Sender<()>,
    /// The pumps there were before this app ([`queue::pumps`]).
    pumps: u64,
}

impl Drop for End {
    fn drop(&mut self) {
        // A panic, or no app was ever shown (the window couldn't be made):
        // NSH ends the process with an error, as it says.
        if thread::panicking() || queue::pumps() == self.pumps {
            return;
        }
        // Nobody listens if the main thread gave up on the app (`GRACE`).
        // The process is still the script's to end.
        let _ = self.ended.send(());
        loop {
            thread::park();
        }
    }
}
