//! `popover`: nsh-base places the panel, closes it and moves the focus.
//! Python owns its look and whether it is open.

use nsh_base::PopoverEvent;
use nsh_core::prelude::*;
use pyo3::{prelude::*, types::PyDict};

use crate::{bridge, props, tree};

pub(super) fn build(
    py: Python<'_>,
    props: &Bound<'_, PyDict>,
    children: &Bound<'_, PyAny>,
) -> PyResult<AnyElement> {
    let mut el = nsh_base::popover()
        .offset(OFFSET)
        .popup_class(props::optional_string(props, "class_")?)
        .popup_starting_class(props::optional_string(props, "hidden_class")?)
        .popup_ending_class(props::optional_string(props, "hidden_class")?);
    if let Some(side) = props::get(props, "placement")? {
        el = el.placement(placement(&side.extract::<String>()?));
    }
    if let Some(side) = props::get(props, "align")? {
        el = el.align(align(&side.extract::<String>()?));
    }
    if let Some(trigger) = props::get(props, "trigger")? {
        el = el.trigger(one(tree::children(py, &trigger)?));
    }
    if let Some(open) = props::get(props, "open")? {
        el = el.open(props::boolean(&open)?.map(Some));
    }
    if let Some(handler) = props::get(props, "on_open_change")? {
        let handler = handler.unbind();
        el = el.on_open_change(move |event: &PopoverEvent| {
            if let PopoverEvent::OpenChange(open, _) = event {
                bridge::emit(&handler, (*open,));
            }
        });
    }
    let children = children.clone().unbind();
    let test_id = props::get(props, "test_id")?
        .map(|id| id.extract::<String>())
        .transpose()?;
    // A region: its children are made when the panel is, on each opening.
    Ok(el
        .child(dynamic(move || {
            let mut made =
                bridge::call(|py| tree::children(py, children.bind(py))).unwrap_or_default();
            made.extend(test_id.as_deref().map(props::probe));
            made
        }))
        .into_element())
}

/// What a popup is placed at: an element as it is, so it hears the press
/// itself, or anything else in a view.
pub(super) fn one(mut made: Vec<AnyElement>) -> AnyElement {
    match made.len() {
        1 => made.remove(0),
        _ => view().children(made).into_element(),
    }
}

/// The gap between a popup and what opens it.
pub(super) const OFFSET: Points = px(6.0);

/// The side of the trigger called `name` (Python checked it).
pub(super) fn placement(name: &str) -> Placement {
    match name {
        "top" => Placement::Top,
        "left" => Placement::Left,
        "right" => Placement::Right,
        _ => Placement::Bottom,
    }
}

/// How a popup lines up with its trigger.
pub(super) fn align(name: &str) -> Align {
    match name {
        "start" => Align::Start,
        "end" => Align::End,
        _ => Align::Center,
    }
}
