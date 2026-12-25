use pyo3::prelude::*;

mod alert_dialog;
mod app;
#[cfg(target_os = "windows")]
mod app_windows;
mod asked;
mod bridge;
mod each;
mod elements;
#[cfg(not(target_arch = "wasm32"))]
mod headless;
mod kernels;
mod props;
mod queue;
mod schedule;
mod signal;
mod toast;
mod tree;
#[cfg(not(target_os = "emscripten"))]
mod tui;
mod window;

#[pymodule]
fn _core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add("__version__", env!("CARGO_PKG_VERSION"))?;
    m.add_function(wrap_pyfunction!(alert_dialog::alert_dialog, m)?)?;
    m.add_function(wrap_pyfunction!(app::run, m)?)?;
    #[cfg(not(target_os = "emscripten"))]
    m.add_function(wrap_pyfunction!(tui::run_tui, m)?)?;
    m.add_function(wrap_pyfunction!(signal::in_engine, m)?)?;
    m.add_function(wrap_pyfunction!(signal::notify_all, m)?)?;
    m.add_function(wrap_pyfunction!(elements::element_kinds, m)?)?;
    m.add_function(wrap_pyfunction!(elements::text_width, m)?)?;
    m.add_class::<signal::Trigger>()?;
    m.add_function(wrap_pyfunction!(window::quit, m)?)?;
    m.add_function(wrap_pyfunction!(window::current_window, m)?)?;
    m.add_class::<window::Window>()?;
    m.add_function(wrap_pyfunction!(toast::toast_show, m)?)?;
    m.add_function(wrap_pyfunction!(toast::toast_dismiss, m)?)?;
    m.add_class::<elements::VideoRef>()?;
    #[cfg(not(target_arch = "wasm32"))]
    m.add_class::<headless::Headless>()?;
    kernels::register(m)?;
    queue::register(m)?;
    Ok(())
}
