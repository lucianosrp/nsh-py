//! `view`: a flexbox container (`nsh.view`). Components give the ones that
//! are buttons with no words an `accessibility_label`.

use nsh_core::prelude::*;
use pyo3::{prelude::*, types::PyDict};

use crate::{props, tree};

pub(super) fn build(
    py: Python<'_>,
    props: &Bound<'_, PyDict>,
    children: &Bound<'_, PyAny>,
) -> PyResult<AnyElement> {
    let mut el = props::common(view(), props)?;
    if let Some(label) = props::get(props, "accessibility_label")? {
        el = el.label(props::string(&label)?);
    }
    for child in tree::children(py, children)? {
        el = el.child(child);
    }
    Ok(el.into_element())
}
