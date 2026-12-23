//! `date_picker`: nsh-base owns the calendar, its keyboard and the popup.
//! Python owns the look, the names of days and months, and the dates: one,
//! or `(start, end)` for a range, or `None`.

use std::rc::Rc;

use chrono::NaiveDate;
use nsh_base::{
    CalendarEntry, CalendarItemKind, DatePickerValue, DateRangePreset, DateTime, Matcher,
    PickedDate,
};
use nsh_core::{element::Reactive, prelude::*};
use pyo3::{prelude::*, types::PyDict};

use super::popover;
use crate::{bridge, props, tree};

pub(super) fn build(
    py: Python<'_>,
    props: &Bound<'_, PyDict>,
    children: &Bound<'_, PyAny>,
) -> PyResult<AnyElement> {
    let class = |name| props::optional_string(props, name);
    let range = props::required(props, "range")?.is_truthy()?;
    let months: u32 = props::required(props, "months")?.extract()?;
    let names = Names {
        days: props::required(props, "day_names")?.extract()?,
        months: props::required(props, "month_names")?.extract()?,
        year_too: months > 1,
    };
    let text_class = props::text(props, "item_text_class")?;
    let label_class = props::text(props, "label_class")?;
    let first: Py<PyAny> = props::required(props, "first")?.unbind();
    let last: Py<PyAny> = props::required(props, "last")?.unbind();
    let day = |f: Py<PyAny>| {
        move || {
            bridge::call(|py| f.bind(py).call0()?.extract::<Option<NaiveDate>>()).unwrap_or(None)
        }
    };
    let (first, last) = (day(first), day(last));

    let mut el = nsh_base::date_picker()
        .app_class(class("class_")?)
        .range(range)
        .number_of_months(months)
        .first_day_of_week(props::required(props, "first_day_of_week")?.extract::<u32>()?)
        .value(value(props::required(props, "value")?, range))
        .disabled_matcher(move || Some(Matcher::interval(first(), last())))
        .offset(popover::OFFSET)
        .popup_class(class("popup_class")?)
        .popup_starting_class(class("popup_hidden_class")?)
        .popup_ending_class(class("popup_hidden_class")?)
        .content_class(class("content_class")?)
        .presets_class(class("presets_class")?)
        .preset_class(class("preset_class")?)
        .calendar_class(class("calendar_class")?)
        .header_class(class("header_class")?)
        .body_class(class("body_class")?)
        .month_class(class("month_class")?)
        .item_class(class("item_class")?)
        .clear_button_class(class("clear_class")?)
        .accessibility_label(class("accessibility_label")?)
        .previous_accessibility_label("Previous")
        .next_accessibility_label("Next")
        .clear_button_accessibility_label("Clear")
        .clear_button(text("✕"))
        .render_item(move |item: &CalendarEntry| {
            text(names.of(item)).app_class(match item.kind {
                CalendarItemKind::Weekday => label_class.clone(),
                _ => text_class.clone(),
            })
        })
        .trigger(popover::one(tree::children(py, children)?));
    if let Some(presets) = props::get(props, "presets")? {
        let presets = presets.unbind();
        el = el.presets(move || {
            bridge::call(|py| {
                presets
                    .bind(py)
                    .call0()?
                    .extract::<Vec<(String, Bound<'_, PyAny>)>>()?
                    .into_iter()
                    .map(|(label, value)| {
                        Ok(DateRangePreset::date_time(label, date_time(&value, range)?))
                    })
                    .collect::<PyResult<Vec<_>>>()
            })
            .unwrap_or_default()
        });
    }
    if let Some(clearable) = props::get(props, "clearable")? {
        el = el.cleanable(props::boolean(&clearable)?);
    }
    if let Some(disabled) = props::get(props, "disabled")? {
        el = el.disabled(props::boolean(&disabled)?);
    }
    if let Some(handler) = props::get(props, "on_change")? {
        let handler = handler.unbind();
        el = el.on_change(move |picked: &PickedDate| {
            let day = |at: Option<chrono::NaiveDateTime>| at.map(|at| at.date());
            match picked.value {
                DateTime::Single(at) => bridge::emit(&handler, (day(at),)),
                DateTime::Range(Some(start), Some(end)) => {
                    bridge::emit(&handler, ((start.date(), end.date()),));
                }
                DateTime::Range(..) => bridge::emit(&handler, (None::<NaiveDate>,)),
            }
        });
    }
    Ok(el.into_element())
}

/// What the calendar's items are called.
struct Names {
    /// From Sunday.
    days: Vec<String>,
    /// From January.
    months: Vec<String>,
    /// Whether a month's title says its year (several show side by side).
    year_too: bool,
}

impl Names {
    fn of(&self, item: &CalendarEntry) -> String {
        let month = || {
            let at = (item.value - 1).max(0) as usize;
            self.months.get(at).cloned().unwrap_or_default()
        };
        match item.kind {
            CalendarItemKind::Previous => "‹".to_owned(),
            CalendarItemKind::Next => "›".to_owned(),
            CalendarItemKind::Weekday => self
                .days
                .get(item.value as usize)
                .cloned()
                .unwrap_or_default(),
            CalendarItemKind::MonthToggle if self.year_too => format!("{} {}", month(), item.year),
            CalendarItemKind::MonthToggle | CalendarItemKind::Month => month(),
            _ => item.value.to_string(),
        }
    }
}

/// The picker's value, bound to the callable `read`.
fn value(read: Bound<'_, PyAny>, range: bool) -> Reactive<DatePickerValue> {
    let read = read.unbind();
    Reactive::Bound(Rc::new(move || {
        DatePickerValue::Controlled(
            bridge::call(|py| date_time(&read.bind(py).call0()?, range))
                .unwrap_or(DateTime::Single(None)),
        )
    }))
}

/// A `date`, a `(start, end)` of them for a range, or `None`.
fn date_time(value: &Bound<'_, PyAny>, range: bool) -> PyResult<DateTime> {
    if range {
        return Ok(match value.extract::<Option<(NaiveDate, NaiveDate)>>()? {
            Some(ends) => ends.into(),
            None => DateTime::Range(None, None),
        });
    }
    Ok(match value.extract::<Option<NaiveDate>>()? {
        Some(day) => day.into(),
        None => DateTime::Single(None),
    })
}
