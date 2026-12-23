//! `nsh.toast`: short messages over the app, stacked in a corner.
//!
//! nsh-base owns how they behave: `ToastManager` their lifecycle (enter,
//! time out, leave), `ToastStack` how they pile up and fan out under the
//! pointer, `Toast` the swipe and what a screen reader reads. This module
//! keeps the app's one stack of them ([`layer`], in every app's root) and
//! shows what Python asks for. Python owns the look, contents and classes.
//!
//! The layer is empty, with no timer running, until there is a toast.

use std::{
    cell::{Cell, RefCell},
    rc::Rc,
    time::Duration,
};

use nsh_base::{
    Anchor, ToastManager, ToastMotion, ToastOptions, ToastTransitionStatus, toast, toast_stack,
};
use nsh_core::{element::Reactive, prelude::*, time::now};
use pyo3::{prelude::*, types::PyDict};

use crate::{bridge, props, queue, tree};

/// How wide toasts are, and how far they stay from the window's edges.
const WIDTH: f32 = 360.0;
const MARGIN: f32 = 16.0;
/// How many show at a time; older ones wait for these to go.
const VISIBLE: usize = 3;
/// How often a toast's time is looked at, while there is one.
const TICK: Duration = Duration::from_millis(50);

/// What a toast shows, as Python made it.
struct Content {
    /// `() -> children`, called once, when it comes on screen.
    children: Py<PyAny>,
    /// What a screen reader reads: a string, or a callable.
    label: Reactive<SharedString>,
    class: Option<SharedString>,
    hidden_class: Option<SharedString>,
}

/// A toast on screen: its id, content and phase.
#[derive(Clone)]
struct Shown(u64, Rc<Content>, ToastTransitionStatus);

impl PartialEq for Shown {
    fn eq(&self, other: &Self) -> bool {
        self.0 == other.0 && Rc::ptr_eq(&self.1, &other.1) && self.2 == other.2
    }
}

type Manager = ToastManager<u64, Rc<Content>>;

/// The app's toasts, one of these per app (`global`).
#[derive(Clone)]
struct Toasts {
    manager: Rc<RefCell<Manager>>,
    shown: Vec<Shown>,
}

impl Default for Toasts {
    fn default() -> Self {
        Self {
            manager: Rc::new(RefCell::new(ToastManager::new(ToastMotion::sonner()))),
            shown: Vec::new(),
        }
    }
}

/// Changes the toasts with `change`, which says whether it did anything,
/// and shows what came of it.
fn change(change: impl FnOnce(&mut Manager) -> bool) {
    let toasts = global::<Toasts>();
    let changed = toasts.with_untracked(|t| {
        let mut manager = t.manager.borrow_mut();
        // One that newer ones pushed out leaves without coming back.
        let leaves_unseen = |id: &u64, status| {
            status == ToastTransitionStatus::Ending && !t.shown.iter().any(|s| s.0 == *id)
        };
        change(&mut manager).then(|| {
            manager
                .visible(VISIBLE)
                .filter(|(id, _, status)| !leaves_unseen(id, *status))
                .map(|(id, content, status)| Shown(*id, content.clone(), status))
                .collect()
        })
    });
    if let Some(shown) = changed {
        toasts.update(|t| t.shown = shown);
    }
}

/// Shows toast `id`: `children()` in its box, for `seconds` (`None`: until
/// it is dismissed). Safe from any thread; does nothing with no app.
#[pyfunction]
#[pyo3(signature = (id, children, *, label, seconds, classes))]
pub(crate) fn toast_show(
    id: u64,
    children: Py<PyAny>,
    label: Py<PyAny>,
    seconds: Option<f64>,
    classes: &Bound<'_, PyDict>,
) -> PyResult<()> {
    let class = props::text(classes, "class_")?;
    let hidden_class = props::text(classes, "hidden_class")?;
    let timeout = seconds.map(Duration::from_secs_f64);
    queue::on_engine(move || {
        let label = bridge::call(|py| props::string(label.bind(py)))
            .unwrap_or_else(|| Reactive::Static(SharedString::default()));
        let content = Rc::new(Content {
            children,
            label,
            class,
            hidden_class,
        });
        change(|m| {
            m.push(id, content, ToastOptions::timeout(timeout), now());
            true
        });
    });
    Ok(())
}

/// Takes toast `id` away, if it is still there. Safe from any thread, and
/// always posted: showing it may be too, from another thread, and comes first.
#[pyfunction]
pub(crate) fn toast_dismiss(id: u64) {
    let _ = queue::post(Box::new(move || change(|m| m.dismiss(&id, now()))));
}

/// The app's toasts, over its content at the bottom right.
pub(crate) fn layer() -> AnyElement {
    let toasts = global::<Toasts>();
    when(
        move || toasts.with(|t| !t.shown.is_empty()),
        move || {
            // Their time stands still under the pointer. Not a signal: when
            // the engine is busy, NSH runs a late tick once more after the
            // last toast, and this with it, is gone.
            let paused = Rc::new(Cell::new(false));
            let expanded = paused.clone();
            set_interval(TICK, move || {
                change(|m| m.advance(now(), paused.get()).changed);
            });
            overlay()
                .absolute()
                .right_0()
                .bottom_0()
                .w_full()
                .max_w(px(WIDTH + 2.0 * MARGIN))
                .p(px(MARGIN))
                .pointer_events(PointerEvents::BoxNone)
                .child(
                    toast_stack()
                        .placement(Anchor::BottomRight)
                        .on_expanded_change(move |now: &bool| expanded.set(*now))
                        .on_cancel(|| {
                            change(|m| {
                                let newest = m
                                    .iter()
                                    .rfind(|(.., status)| *status != ToastTransitionStatus::Ending)
                                    .map(|(id, ..)| *id);
                                newest.is_some_and(|id| m.dismiss(&id, now()))
                            })
                        })
                        .child(each(
                            move || toasts.with(|t| t.shown.clone()),
                            |shown| shown.0,
                            |shown, _| row(shown),
                        )),
                )
        },
    )
    .into_element()
}

fn row(shown: ReadSignal<Shown>) -> impl IntoElement {
    let Shown(id, content, _) = shown.get_untracked();
    let children = bridge::call(|py| tree::children(py, &content.children.bind(py).call0()?));
    let label = content.label.clone();
    toast()
        .transition_status(move || shown.get().2)
        .accessibility_label(label.map(Some))
        .on_dismiss_request(move || change(|m| m.dismiss(&id, now())))
        .app_class(content.class.clone())
        .starting_class(content.hidden_class.clone())
        .ending_class(content.hidden_class.clone())
        .swiping_class("transition-none")
        .children(children.unwrap_or_default())
}
