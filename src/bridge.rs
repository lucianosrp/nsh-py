//! Calling Python from the engine thread.
//!
//! Every call into Python from NSH (a component's view, a binding, a
//! listener) goes through [`call`]: it attaches to the interpreter, marks
//! the thread as inside the engine (so `nsh.signal` can use NSH's reactive
//! graph) and turns a Python exception into a log record instead of a
//! crash.

use std::cell::Cell;

use pyo3::{call::PyCallArgs, prelude::*, sync::PyOnceLock, types::PyModule};

thread_local! {
    /// How deep this thread is in calls from the engine into Python.
    static ENGINE_DEPTH: Cell<u32> = const { Cell::new(0) };
}

/// Whether Python code running now was called by the engine: NSH's
/// reactive graph is entered and can be used.
pub(crate) fn in_engine() -> bool {
    ENGINE_DEPTH.with(Cell::get) > 0
}

/// Runs `f` marked as inside the engine (see [`in_engine`]). Used for what
/// runs on the engine thread: calls into Python and queued jobs.
pub(crate) fn enter<R>(f: impl FnOnce() -> R) -> R {
    struct Leave;
    impl Drop for Leave {
        fn drop(&mut self) {
            ENGINE_DEPTH.with(|d| d.set(d.get() - 1));
        }
    }
    ENGINE_DEPTH.with(|d| d.set(d.get() + 1));
    let _leave = Leave;
    f()
}

/// Runs `f` with the GIL, marked as inside the engine. A Python exception
/// it returns is logged (`nsh` logger) and becomes `None`.
pub(crate) fn call<R>(f: impl FnOnce(Python<'_>) -> PyResult<R>) -> Option<R> {
    Python::attach(|py| {
        enter(|| match f(py) {
            Ok(value) => Some(value),
            Err(err) => {
                report(py, err);
                None
            }
        })
    })
}

/// Calls a Python handler with `args`; what it returns means nothing.
pub(crate) fn emit(handler: &Py<PyAny>, args: impl for<'py> PyCallArgs<'py>) {
    call(|py| handler.call1(py, args).map(drop));
}

/// Logs a Python exception raised by app code: through
/// `nsh._runtime.report_exception`, or printed if that fails too.
pub(crate) fn report(py: Python<'_>, err: PyErr) {
    static REPORT: PyOnceLock<Py<PyAny>> = PyOnceLock::new();
    let reporter = REPORT.get_or_try_init(py, || {
        PyModule::import(py, "nsh._runtime")
            .and_then(|m| m.getattr("report_exception"))
            .map(Bound::unbind)
    });
    let reported = reporter.and_then(|r| r.call1(py, (err.value(py),)).map(drop));
    if let Err(failed) = reported {
        err.print(py);
        failed.print(py);
    }
}
