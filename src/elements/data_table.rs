//! `data_table`: nsh-base owns the virtual rows, scrolling, keyboard,
//! column widths and accessibility. The data stays in Python.
//!
//! The table asks Python for a *window* of rows, formatted: once when the
//! data or the sort changes, and again when scrolling leaves the window it
//! holds. Between those, scrolling never enters Python.

use std::{cell::Cell, rc::Rc};

use nsh_base::{
    DataTableAlign, DataTableCellClass, DataTableClasses, DataTableColumn, DataTableColumnPress,
    DataTableRange, DataTableRows, DataTableSelection, DataTableSort, DataTableSortDirection,
    DataTableTarget, data_table::ColumnFixed,
};
use nsh_core::{element::Reactive, prelude::*};
use pyo3::{prelude::*, pybacked::PyBackedStr, types::PyDict};

use crate::{bridge, props, tree};

/// How many rows beyond those in view a window holds, on each side.
const MARGIN: u32 = 64;

/// Rows as Python hands them over.
#[derive(Clone, Default, PartialEq)]
struct Window {
    /// How many rows there are in all.
    total: u32,
    /// The row the window starts at.
    start: u32,
    /// How many rows it holds.
    len: u32,
    rows: DataTableRows,
    classes: Vec<DataTableCellClass>,
}

/// `(row in the window, column, classes)`.
type CellClass = (u32, u32, String);
/// `(total, start, a list of texts per column, classes of single cells)`.
type PyWindow = (u32, u32, Vec<Vec<PyBackedStr>>, Vec<CellClass>);
/// `(key, title, width, align right, sortable, pinned, cell classes)`.
type PyColumn = (String, String, Option<f32>, bool, bool, bool, String);

pub(super) fn build(
    _py: Python<'_>,
    props: &Bound<'_, PyDict>,
    children: &Bound<'_, PyAny>,
) -> PyResult<AnyElement> {
    let handler = |name: &str| -> PyResult<Option<Rc<Py<PyAny>>>> {
        Ok(props::get(props, name)?.map(|f| Rc::new(f.unbind())))
    };
    let label = match props::get(props, "accessibility_label")? {
        Some(label) => props::string(&label)?.map(Some),
        None => Reactive::Static(None),
    };
    let row_height = Points(props::required(props, "row_height")?.extract::<f32>()?);
    let striped = props::required(props, "striped")?.is_truthy()?;
    let selectable = props::required(props, "selectable")?.is_truthy()?;
    let classes = classes(props)?;
    let selection = handler("selection")?;
    let sort = handler("sort")?;
    let on_select = handler("on_select")?;
    let on_activate = handler("on_activate")?;
    let on_sort = handler("on_sort")?;
    let empty = children.clone().unbind();

    let columns = columns_memo(
        &props::required(props, "columns")?,
        props::required(props, "cell_padding")?.extract::<f32>()?,
    );
    // A guess, until the table knows its height.
    let in_view = Rc::new(Cell::new((0, MARGIN)));
    let held = Rc::new(Cell::new((0, 0, 0)));
    let left = signal_with((), SignalEquals::Never);
    let window = window_memo(
        &props::required(props, "rows")?,
        left,
        in_view.clone(),
        held.clone(),
        columns,
    );

    // NSH 0.11.0 draws a title once, and cells by the column they were made
    // for: other columns need another table.
    let table = dynamic(move || {
        let (in_view, held) = (in_view.clone(), held.clone());
        let mut el = nsh_base::data_table()
            .flex_1()
            .columns(columns.get())
            .row_count(move || Some(window.with(|w| w.total)))
            .data_start(move || window.with(|w| w.start))
            .data(move || window.with(|w| w.rows.clone()))
            .cell_classes(move || window.with(|w| w.classes.clone()))
            .on_visible_rows_change(move |rows: &DataTableRange| {
                in_view.set((rows.start, rows.end));
                if !holds(held.get(), in_view.get()) {
                    left.set(());
                }
            })
            .classes(classes.clone())
            .row_height(row_height)
            .header_height(Some(Points(row_height.0 + 4.0)))
            .stripe(striped)
            // Only rows select: copying a column or a range of cells would
            // only see the rows of the window.
            .column_selectable(false)
            .row_selectable(selectable)
            .accessibility_label(label.clone());
        if let Some(f) = selection.clone() {
            el = el.selection(move || Some(selected(&f)));
        }
        if let Some(f) = sort.clone() {
            el = el.sort(move || sorted(&f, columns));
        }
        if let Some(f) = on_select.clone() {
            el = el.on_selection_change(move |selection: &Option<DataTableSelection>| {
                bridge::emit(&f, (selection.and_then(|s| s.row),));
            });
        }
        if let Some(f) = on_activate.clone() {
            let double = f.clone();
            el = el
                .on_row_activate(move |row: &u32| bridge::emit(&f, (*row,)))
                .on_double_press(move |target: &DataTableTarget| {
                    if let Some(row) = target.row {
                        bridge::emit(&double, (row,));
                    }
                });
        }
        if let Some(f) = on_sort.clone() {
            // The arrows say what comes next, a title only which column.
            let title = f.clone();
            el = el
                .on_sort_change(move |sort: &Option<DataTableSort>| {
                    let column = sort.as_ref().and_then(|sort| {
                        columns.with_untracked(|c| c.iter().position(|c| c.key == sort.key))
                    });
                    let descending = sort
                        .as_ref()
                        .is_some_and(|s| s.direction == DataTableSortDirection::Descending);
                    bridge::emit(&f, (column, descending));
                })
                .on_column_press(move |press: &DataTableColumnPress| {
                    bridge::emit(&title, (press.column,));
                });
        }
        for child in bridge::call(|py| tree::children(py, empty.bind(py))).unwrap_or_default() {
            el = el.empty(child);
        }
        Some(el)
    });
    Ok(props::common(view(), props)?.child(table).into_element())
}

fn classes(props: &Bound<'_, PyDict>) -> PyResult<DataTableClasses> {
    let part = |name: &str| -> PyResult<Option<SharedString>> {
        props::get(props, name)?
            .map(|v| Ok(v.extract::<String>()?.into()))
            .transpose()
    };
    let mut classes = DataTableClasses::default();
    classes.header = part("header_class")?;
    classes.header_cell = part("header_cell_class")?;
    classes.sort_indicator = part("sort_class")?;
    classes.sort_ascending = part("sort_arrow_class")?;
    classes.sort_descending = part("sort_arrow_class")?;
    classes.resize_handle = part("resize_handle_class")?;
    classes.move_indicator = part("move_indicator_class")?;
    classes.row = part("row_class")?;
    classes.row_odd = part("row_odd_class")?;
    classes.row_hover = part("row_hover_class")?;
    classes.row_selected = part("row_selected_class")?;
    classes.cell = part("cell_class")?;
    classes.fixed_edge = part("pinned_edge_class")?;
    classes.empty = part("empty_class")?;
    Ok(classes)
}

/// The columns, from Python's `columns()`. `padding` is a cell's, left and
/// right together: a column is as wide as its widest text and that.
fn columns_memo(columns: &Bound<'_, PyAny>, padding: f32) -> Memo<Vec<DataTableColumn>> {
    let f = columns.clone().unbind();
    computed(move || {
        let made: Vec<PyColumn> =
            bridge::call(|py| f.bind(py).call0()?.extract()).unwrap_or_default();
        made.into_iter()
            .map(|(key, title, width, end, sortable, pinned, class)| {
                let mut column = DataTableColumn::default();
                column.key = key.into();
                column.title = Some(title.into());
                column.fit_padding = Some(Points(padding));
                match width {
                    Some(width) => column.width = Some(Points(width)),
                    None => {
                        column.auto_fit = true;
                        column.grow = Some(1.0);
                    }
                }
                column.min_width = Some(Points(48.0));
                if end {
                    column.align = DataTableAlign::End;
                }
                column.sortable = sortable;
                if pinned {
                    column.fixed = ColumnFixed::Left;
                }
                column.cell_class = Some(class.into());
                column
            })
            .collect()
    })
}

/// The rows held, from Python's `rows(start, stop)`: those in view and some
/// around them. Made again when what that reads changes (the data, the sort)
/// and when the view has `left` them.
fn window_memo(
    rows: &Bound<'_, PyAny>,
    left: Signal<()>,
    in_view: Rc<Cell<(u32, u32)>>,
    held: Rc<Cell<(u32, u32, u32)>>,
    columns: Memo<Vec<DataTableColumn>>,
) -> Memo<Window> {
    let f = rows.clone().unbind();
    computed(move || {
        left.get();
        let around = around(in_view.get());
        let made: Option<PyWindow> = bridge::call(|py| f.bind(py).call1(around)?.extract());
        let (total, start, texts, classes) = made.unwrap_or_default();
        let len = texts.first().map_or(0, Vec::len);
        let data = columns.with(|columns| {
            columns
                .iter()
                .zip(&texts)
                .fold(DataTableRows::new(len), |data, (column, texts)| {
                    data.texts(&column.key, texts)
                })
        });
        let len = len as u32;
        held.set((total, start, len));
        Window {
            total,
            start,
            len,
            rows: data,
            classes: classes
                .into_iter()
                .map(|(row, column, class)| {
                    let mut cell = DataTableCellClass::default();
                    cell.row = start + row;
                    cell.column = column;
                    cell.class = class.into();
                    cell
                })
                .collect(),
        }
    })
}

/// Whether the window `held` (the total, the start and the length) has the
/// rows `in_view`.
fn holds(held: (u32, u32, u32), in_view: (u32, u32)) -> bool {
    let (total, start, len) = held;
    in_view.0.min(total) >= start && in_view.1.min(total) <= start + len
}

/// The window to ask for when `in_view` are.
fn around(in_view: (u32, u32)) -> (u32, u32) {
    (
        in_view.0.saturating_sub(MARGIN),
        in_view.1.saturating_add(MARGIN),
    )
}

/// Python's `selection()`: the row drawn as selected, or `None`.
fn selected(f: &Py<PyAny>) -> DataTableSelection {
    let mut selection = DataTableSelection::default();
    selection.row = bridge::call(|py| f.bind(py).call0()?.extract()).unwrap_or_default();
    selection
}

/// Python's `sort()`: `(column number, descending)`, or `None`.
fn sorted(f: &Py<PyAny>, columns: Memo<Vec<DataTableColumn>>) -> Option<DataTableSort> {
    let (column, descending): (usize, bool) =
        bridge::call(|py| f.bind(py).call0()?.extract::<Option<(usize, bool)>>()).flatten()?;
    let mut sort = DataTableSort::default();
    sort.key = columns.with(|c| c.get(column).map(|c| c.key.clone()))?;
    if descending {
        sort.direction = DataTableSortDirection::Descending;
    }
    Some(sort)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_window_is_asked_for_only_when_scrolling_leaves_it() {
        let held = (100_000, 0, 128);
        assert!(holds(held, (0, 20)));
        assert!(holds(held, (108, 128)));
        assert!(!holds(held, (109, 129)));
        assert_eq!(around((109, 129)), (45, 193));
    }

    #[test]
    fn the_last_rows_need_nothing_past_the_end() {
        assert!(holds((100, 50, 50), (90, 110)));
        assert!(holds((0, 0, 0), (0, 0)));
    }
}
