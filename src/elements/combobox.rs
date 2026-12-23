//! `combobox`: nsh-base owns the field, the list and what filters it.
//! Python owns the look and the chosen values.

use nsh_base::SelectEntry;
use nsh_core::prelude::*;
use pyo3::{prelude::*, types::PyDict};

use super::{popover, select};
use crate::{asked::Asked, bridge, props, tree};

pub(super) fn build(
    py: Python<'_>,
    props: &Bound<'_, PyDict>,
    children: &Bound<'_, PyAny>,
) -> PyResult<AnyElement> {
    let class = |name| props::optional_string(props, name);
    let mut el = nsh_base::combobox()
        .offset(popover::OFFSET)
        .app_class(class("class_")?)
        .input_class(class("input_class")?)
        .popup_class(class("popup_class")?)
        .popup_starting_class(class("popup_hidden_class")?)
        .popup_ending_class(class("popup_hidden_class")?)
        .list_class(class("list_class")?)
        .item_class(class("item_class")?)
        .clear_button_class(class("clear_class")?)
        .placeholder(class("placeholder")?)
        .accessibility_label(class("accessibility_label")?)
        .clear_button_accessibility_label("Clear")
        .clear_button(text("✕"));
    if let Some(options) = props::get(props, "options")? {
        el = el.items(select::items_binding(&options)?);
    }
    let asked = Asked::new();
    if let Some(value) = props::get(props, "value")? {
        let value = value.unbind();
        // Read once per change, by the field and every row in view.
        let chosen = computed(move || {
            bridge::call(|py| value.bind(py).call0()?.extract::<Vec<String>>())
                .unwrap_or_default()
                .into_iter()
                .map(SharedString::from)
                .collect::<Vec<_>>()
        });
        let check = props::text(props, "check_class")?;
        el = el
            .value(move || Some(asked.or(|| chosen.get())))
            .render_item(move |item: &SelectEntry| {
                let (value, check) = (item.value.clone(), check.clone());
                view()
                    .flex_row()
                    .items_center()
                    .child(text(item.title.clone()).flex_1())
                    .child(when(
                        move || chosen.with(|c| c.contains(&value)),
                        move || text("✓").app_class(check.clone()),
                    ))
            });
    }
    if let Some(multiple) = props::get(props, "multiple")? {
        el = el.multiple(props::boolean(&multiple)?);
    }
    if let Some(clearable) = props::get(props, "clearable")? {
        el = el.cleanable(props::boolean(&clearable)?);
    }
    if let Some(disabled) = props::get(props, "disabled")? {
        el = el.disabled(props::boolean(&disabled)?);
    }
    if let Some(id) = props::get(props, "test_id")? {
        el = el.input_test_id(id.extract::<String>()?);
    }
    if let Some(chips) = props::get(props, "chips")? {
        el = el.prefix(popover::one(tree::children(py, &chips)?));
    }
    if let Some(empty) = props::get(props, "empty")? {
        el = el.empty(popover::one(tree::children(py, &empty)?));
    }
    if let Some(handler) = props::get(props, "on_change")? {
        let handler = handler.unbind();
        el = el.on_change(move |values: &Vec<SharedString>| {
            let texts: Vec<String> = values.iter().map(|v| v.to_string()).collect();
            // It adds to and removes from what was chosen last, also when
            // the app kept its value.
            asked.ask(values.clone(), || bridge::emit(&handler, (texts,)));
        });
    }
    Ok(el
        .trigger_button(popover::one(tree::children(py, children)?))
        .into_element())
}
