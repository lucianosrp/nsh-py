//! `split_view`: panes side by side, or stacked, and nsh-base's handles
//! between them. A drag moves them in the core, frame by frame; Python
//! hears the sizes once it ends.

use nsh_base::{resizable_panel, resizable_panel_group};
use nsh_core::{geometry::Axis, prelude::*};
use pyo3::{prelude::*, types::PyDict};

use crate::{asked::Asked, bridge, props, tree};

pub(super) fn build(
    py: Python<'_>,
    props: &Bound<'_, PyDict>,
    children: &Bound<'_, PyAny>,
) -> PyResult<AnyElement> {
    let read: Py<PyAny> = props::required(props, "sizes")?.unbind();
    let asked = Asked::new();
    let sizes = computed(move || {
        asked.or(|| {
            bridge::call(|py| read.bind(py).call0()?.extract::<Vec<Option<f32>>>())
                .unwrap_or_default()
        })
    });
    let least: Vec<f32> = props::required(props, "min_sizes")?.extract()?;
    let axis = match props::required(props, "vertical")?.is_truthy()? {
        true => Axis::Vertical,
        false => Axis::Horizontal,
    };
    let mut el = resizable_panel_group()
        .axis(axis)
        .app_class(props::optional_string(props, "class_")?)
        .handle_class(props::optional_string(props, "handle_class")?)
        .handle_thumb_class(props::optional_string(props, "thumb_class")?)
        .handle_accessibility_label("Resize");
    if let Some(handler) = props::get(props, "on_resize")? {
        let handler = handler.unbind();
        el = el.on_resize(move |sizes: &Vec<Points>| {
            let sizes: Vec<f32> = sizes.iter().map(|size| size.0).collect();
            // The panes keep the sizes they were dragged to until they are
            // given others; one that takes what is left would be stuck.
            asked.ask(sizes.iter().copied().map(Some).collect(), || {
                bridge::emit(&handler, (sizes,));
            });
        });
    }
    for (at, pane) in children.try_iter()?.enumerate() {
        el = el.child(
            resizable_panel()
                .size(move || sizes.with(|s| s.get(at).copied().flatten().map(Points)))
                .min_size(Points(least.get(at).copied().unwrap_or_default()))
                .app_class(props::optional_string(props, "pane_class")?)
                .children(tree::children(py, &pane?)?),
        );
    }
    el = el.children(props::test_probe(props)?);
    Ok(el.into_element())
}
