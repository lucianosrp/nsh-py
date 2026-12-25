//! `progress`: nsh-base's `Progress`, a linear progress bar
//! (`nsh.progress`).
//!
//! Props: `value` (a number or a callable) out of `max` (a number,
//! default 100; nsh-base takes a percentage, so the value is scaled and
//! held to 0..=100), `indeterminate` (a bool or a callable: no value, and
//! the indicator sweeps the track: [`sweeping_bar`]), `track_class` and
//! `indicator_class` (the parts' classes), plus `class_` (on a view around
//! it: `props::with_class`) and `test_id` (`props::test_probe`). The
//! children (a label) come under the track.

use nsh_core::prelude::*;
use pyo3::{prelude::*, types::PyDict};

use crate::{props, tree};

/// How long the indicator takes from one end of the track to the other, in
/// milliseconds.
const SWEEP_MS: f32 = 1000.0;

pub(super) fn build(
    py: Python<'_>,
    props: &Bound<'_, PyDict>,
    children: &Bound<'_, PyAny>,
) -> PyResult<AnyElement> {
    let mut el = nsh_base::progress();
    let max = match props::get(props, "max")? {
        Some(max) => max.extract::<f32>()?,
        None => 100.0,
    };
    if !(max.is_finite() && max > 0.0) {
        return Err(pyo3::exceptions::PyValueError::new_err(format!(
            "progress max must be a positive number, not {max}"
        )));
    }
    if let Some(value) = props::get(props, "value")? {
        el = el.value(props::number(&value)?.map(move |v| v / max * 100.0));
    }
    let track_class = props::optional_string(props, "track_class")?;
    let indicator_class = props::optional_string(props, "indicator_class")?;
    el = el.indicator_class(indicator_class.clone());
    let indeterminate = match props::get(props, "indeterminate")? {
        Some(indeterminate) => props::boolean(&indeterminate)?,
        None => Reactive::Static(false),
    };
    el = el.indeterminate(indeterminate.clone());
    // A terminal has a moving bar of its own.
    el = if nsh_base::terminal::is_terminal() {
        el.track_class(track_class)
    } else {
        let (unknown, track) = (indeterminate.clone(), track_class.clone());
        el.track_class(move || match unknown.get() {
            true => Some("hidden".into()),
            false => track.get(),
        })
        .child(when(indeterminate, move || {
            sweeping_bar(track_class.clone(), indicator_class.clone())
        }))
    };
    for child in tree::children(py, children)? {
        el = el.child(child);
    }
    if let Some(probe) = props::test_probe(props)? {
        el = el.child(probe);
    }
    props::with_class(el, props)
}

/// The track and indicator while the extent is unknown: the indicator goes
/// from end to end and back for as long as it shows.
///
/// nsh-base leaves the motion to the app and has no way to reach its
/// indicator, so this one takes the place of its track. The animation runs
/// in the platform's own animator, not on a timer. An animated offset is in
/// points, so it is the way from end to end, which the indicator's layout
/// tells: a third of the track (`w-1/3`) has two of its own widths to go.
/// It rests in the middle when the user asks for less motion.
fn sweeping_bar(
    track_class: Reactive<Option<SharedString>>,
    indicator_class: Reactive<Option<SharedString>>,
) -> impl IntoElement {
    // Where it is on its way (0 to 1), and how long the way is.
    let (at, way) = (animated_value(0.0), animated_value(0.0));
    effect(move || {
        if reduce_motion() {
            at.set(0.5);
        } else {
            at.keyframes(
                [Keyframe::new(0.0), Keyframe::new(1.0)],
                KeyframeTiming::new(SWEEP_MS)
                    .easing(Easing::Bezier(0.42, 0.0, 0.58, 1.0))
                    .direction(PlaybackDirection::Alternate)
                    .infinite(),
            );
        }
    });
    view().app_class(track_class).child(
        view()
            .app_class(indicator_class)
            .on_layout(move |bounds: &Bounds<Points>| way.set(bounds.size.width.0 * 2.0))
            .bind_translate_x(&at.mul(&way)),
    )
}
