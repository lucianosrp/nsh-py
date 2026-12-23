//! The element kinds Python can build: one file per kind.
//!
//! To add a kind: write `<kind>.rs` with a `build` function, add it to
//! [`KINDS`], and add its Python function in `python/nsh/primitives/`
//! (`tests/test_kinds.py` checks the two lists match). See
//! CONTRIBUTING.md.

use nsh_core::prelude::*;
use pyo3::{prelude::*, types::PyDict};

mod checkbox;
mod combobox;
mod data_table;
mod date_picker;
mod image;
mod input;
mod plot;
mod popover;
mod progress;
mod radio_group;
mod scroll;
mod select;
mod slider;
mod split_view;
mod switch;
mod tab;
mod tabs;
mod text;
mod video;
mod view;

pub(crate) use plot::text_width;
pub(crate) use video::VideoRef;

/// Builds one element of a kind from its props and children.
pub(crate) type Build =
    fn(Python<'_>, &Bound<'_, PyDict>, &Bound<'_, PyAny>) -> PyResult<AnyElement>;

/// Every kind, by the name Python's `Element.kind` uses.
const KINDS: &[(&str, Build)] = &[
    ("checkbox", checkbox::build),
    ("combobox", combobox::build),
    ("data_table", data_table::build),
    ("date_picker", date_picker::build),
    ("image", image::build),
    ("input", input::build),
    ("plot", plot::build),
    ("popover", popover::build),
    ("progress", progress::build),
    ("radio_group", radio_group::build),
    ("scroll", scroll::build),
    ("select", select::build),
    ("slider", slider::build),
    ("split_view", split_view::build),
    ("switch", switch::build),
    ("tab", tab::build),
    ("tabs", tabs::build),
    ("text", text::build),
    ("video", video::build),
    ("view", view::build),
];

/// The builder of `kind`.
pub(crate) fn builder(kind: &str) -> Option<Build> {
    KINDS.iter().find(|(k, _)| *k == kind).map(|(_, b)| *b)
}

/// The kinds' names.
pub(crate) fn kinds() -> Vec<&'static str> {
    KINDS.iter().map(|(k, _)| *k).collect()
}

/// The element kinds this build of nsh knows.
#[pyfunction]
pub(crate) fn element_kinds() -> Vec<&'static str> {
    kinds()
}
