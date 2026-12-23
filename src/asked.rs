//! A value the app controls, for nsh-base parts that go on from what the
//! user did until the value they are given changes: a pane dragged to a
//! size, the options chosen in a combobox.
//!
//! The app may answer with the value there was: it keeps to a limit, puts
//! the panes back, or is a callable that never changes. That is no change,
//! and the part would never hear of it. So it is given what the user asked
//! for, for one turn, and then what the app says.

use nsh_core::prelude::*;

use crate::queue;

/// What the user asked for, while the app is answering.
pub(crate) struct Asked<T: 'static>(Signal<Option<T>>);

// Not derived: that would need a `T` that is `Copy`.
impl<T> Clone for Asked<T> {
    fn clone(&self) -> Self {
        *self
    }
}
impl<T> Copy for Asked<T> {}

impl<T: Clone + PartialEq + Send + 'static> Asked<T> {
    pub(crate) fn new() -> Self {
        Self(signal(None))
    }

    /// The value to give the part: `app`'s, unless it is being asked.
    pub(crate) fn or(&self, app: impl FnOnce() -> T) -> T {
        self.0.get().unwrap_or_else(app)
    }

    /// The user asked for `value`: `tell` the app.
    pub(crate) fn ask(&self, value: T, tell: impl FnOnce()) {
        let asked = self.0;
        asked.set(Some(value));
        tell();
        let _ = queue::post(Box::new(move || {
            // The part may be gone by then.
            asked.try_set(None);
        }));
    }
}
