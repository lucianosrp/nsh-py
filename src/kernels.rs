//! Number crunching for charts: what turns a column of data into what a
//! plot draws, off the GIL.
//!
//! A column crosses as `bytes`: native-endian `f64`s, NaN where a value is
//! missing. That is one memory copy from NumPy, pandas, Polars or
//! `array("d")`, with no Python object per value, and it needs no buffer
//! protocol (not in the stable ABI before Python 3.11).
//!
//! The Python side (`nsh._charts`) decides what to compute; nothing here
//! knows about charts, signals or the engine, so it runs on any thread.

use std::ops::Range;

use pyo3::{exceptions::PyValueError, prelude::*, types::PyBytes};

const F64: usize = size_of::<f64>();
const U32: usize = size_of::<u32>();

pub(crate) fn floats(bytes: &[u8]) -> PyResult<Vec<f64>> {
    let (values, rest) = bytes.as_chunks::<F64>();
    if !rest.is_empty() {
        return Err(PyValueError::new_err(
            "a column must be the bytes of float64 values",
        ));
    }
    Ok(values.iter().map(|b| f64::from_ne_bytes(*b)).collect())
}

fn columns(columns: &[Bound<'_, PyBytes>], len: Option<usize>) -> PyResult<Vec<Vec<f64>>> {
    let columns = columns
        .iter()
        .map(|c| floats(c.as_bytes()))
        .collect::<PyResult<Vec<_>>>()?;
    let len = len.or(columns.first().map(Vec::len)).unwrap_or(0);
    if columns.iter().any(|c| c.len() != len) {
        return Err(PyValueError::new_err("columns must have the same length"));
    }
    Ok(columns)
}

fn to_bytes<'py>(py: Python<'py>, values: &[f64]) -> PyResult<Bound<'py, PyBytes>> {
    PyBytes::new_with(py, values.len() * F64, |out| {
        for (to, value) in out.as_chunks_mut::<F64>().0.iter_mut().zip(values) {
            *to = value.to_ne_bytes();
        }
        Ok(())
    })
}

fn all_to_bytes<'py>(py: Python<'py>, columns: &[Vec<f64>]) -> PyResult<Vec<Bound<'py, PyBytes>>> {
    columns.iter().map(|c| to_bytes(py, c)).collect()
}

/// How rows that land in one group combine.
#[derive(Clone, Copy)]
enum Agg {
    Sum,
    Mean,
    Min,
    Max,
    Count,
}

impl Agg {
    fn parse(name: &str) -> PyResult<Self> {
        Ok(match name {
            "sum" => Agg::Sum,
            "mean" => Agg::Mean,
            "min" => Agg::Min,
            "max" => Agg::Max,
            "count" => Agg::Count,
            _ => {
                return Err(PyValueError::new_err(format!(
                    "unknown agg {name:?}; use sum, mean, min, max or count"
                )));
            }
        })
    }

    /// `values` combined into `cells` groups, `cell_of` naming each row's
    /// (`usize::MAX`: none). A group with no value is NaN, a gap.
    fn combine(self, values: &[f64], cell_of: &[usize], cells: usize) -> Vec<f64> {
        let start = match self {
            Agg::Min => f64::INFINITY,
            Agg::Max => f64::NEG_INFINITY,
            _ => 0.0,
        };
        let mut out = vec![start; cells];
        let mut counts = vec![0u32; cells];
        for (&value, &cell) in values.iter().zip(cell_of) {
            if value.is_nan() || cell == usize::MAX {
                continue;
            }
            counts[cell] += 1;
            let held = &mut out[cell];
            match self {
                Agg::Sum | Agg::Mean => *held += value,
                Agg::Min => *held = held.min(value),
                Agg::Max => *held = held.max(value),
                Agg::Count => *held += 1.0,
            }
        }
        for (value, &count) in out.iter_mut().zip(&counts) {
            match (self, count) {
                (_, 0) => *value = f64::NAN,
                (Agg::Mean, n) => *value /= n as f64,
                _ => {}
            }
        }
        out
    }
}

/// The distinct values of `xs` in order, and each row's place among them
/// (`usize::MAX` for NaN).
fn distinct(xs: &[f64]) -> (Vec<f64>, Vec<usize>) {
    let mut order: Vec<usize> = (0..xs.len()).filter(|&i| !xs[i].is_nan()).collect();
    if !order.is_sorted_by(|&a, &b| xs[a] <= xs[b]) {
        order.sort_by(|&a, &b| xs[a].total_cmp(&xs[b]));
    }
    let mut unique: Vec<f64> = Vec::new();
    let mut place = vec![usize::MAX; xs.len()];
    for row in order {
        // `==`, not the bits: -0.0 and 0.0 are one place.
        if unique.last() != Some(&xs[row]) {
            unique.push(xs[row]);
        }
        place[row] = unique.len() - 1;
    }
    (unique, place)
}

/// Rows grouped by `x`: `(the distinct xs in order, the columns)`.
///
/// Without `by`, a column per one of `ys`. With `by` (a group number per
/// row, NaN for none, under `groups`) `ys` is one column and each group
/// gets a column of its own.
#[pyfunction]
#[pyo3(signature = (x, ys, agg, by=None, groups=0))]
pub(crate) fn pivot<'py>(
    py: Python<'py>,
    x: &[u8],
    ys: Vec<Bound<'py, PyBytes>>,
    agg: &str,
    by: Option<&[u8]>,
    groups: usize,
) -> PyResult<(Bound<'py, PyBytes>, Vec<Bound<'py, PyBytes>>)> {
    let agg = Agg::parse(agg)?;
    let x = floats(x)?;
    let ys = columns(&ys, Some(x.len()))?;
    let by = by.map(floats).transpose()?;
    if by.as_ref().is_some_and(|by| by.len() != x.len()) {
        return Err(PyValueError::new_err("columns must have the same length"));
    }
    let (xs, out) = py.detach(move || {
        let (xs, place) = distinct(&x);
        let out = match by {
            None => ys
                .iter()
                .map(|y| agg.combine(y, &place, xs.len()))
                .collect(),
            Some(by) => {
                let cell_of: Vec<usize> = place
                    .iter()
                    .zip(&by)
                    .map(|(&at, &group)| {
                        if at == usize::MAX || !(group >= 0.0 && (group as usize) < groups) {
                            usize::MAX
                        } else {
                            group as usize * xs.len() + at
                        }
                    })
                    .collect();
                ys.first().map_or_else(Vec::new, |y| {
                    let cells = agg.combine(y, &cell_of, groups * xs.len());
                    (0..groups)
                        .map(|g| cells[g * xs.len()..(g + 1) * xs.len()].to_vec())
                        .collect()
                })
            }
        };
        (xs, out)
    });
    Ok((to_bytes(py, &xs)?, all_to_bytes(py, &out)?))
}

/// The columns piled up: column `i` is the sum of the first `i + 1`, a
/// missing value adding nothing.
#[pyfunction]
pub(crate) fn stack<'py>(
    py: Python<'py>,
    ys: Vec<Bound<'py, PyBytes>>,
) -> PyResult<Vec<Bound<'py, PyBytes>>> {
    let ys = columns(&ys, None)?;
    let out = py.detach(move || {
        let mut total = vec![0.0; ys.first().map_or(0, Vec::len)];
        ys.iter()
            .map(|y| {
                for (sum, value) in total.iter_mut().zip(y) {
                    if !value.is_nan() {
                        *sum += value;
                    }
                }
                total.clone()
            })
            .collect::<Vec<_>>()
    });
    all_to_bytes(py, &out)
}

/// What to pile up when some values are below 0, so that those go down from
/// 0 and the others up: `(each column's values from 0 up, each column's
/// below 0, the way from the top of the first back to 0)`. `None` when none
/// is below 0.
#[pyfunction]
pub(crate) fn up_and_down<'py>(
    py: Python<'py>,
    ys: Vec<Bound<'py, PyBytes>>,
) -> PyResult<Option<UpAndDown<'py>>> {
    let ys = columns(&ys, None)?;
    let split = py.detach(move || {
        if !ys.iter().flatten().any(|&v| v < 0.0) {
            return None;
        }
        let only = |keep: fn(f64) -> bool| -> Vec<Vec<f64>> {
            let kept = |&v: &f64| if keep(v) { v } else { f64::NAN };
            ys.iter().map(|y| y.iter().map(kept).collect()).collect()
        };
        let (ups, downs) = (only(|v| v >= 0.0), only(|v| v < 0.0));
        let mut back = vec![0.0; ys.first().map_or(0, Vec::len)];
        for up in &ups {
            for (sum, value) in back.iter_mut().zip(up) {
                if !value.is_nan() {
                    *sum -= value;
                }
            }
        }
        Some((ups, downs, back))
    });
    split
        .map(|(ups, downs, back)| {
            Ok((
                all_to_bytes(py, &ups)?,
                all_to_bytes(py, &downs)?,
                to_bytes(py, &back)?,
            ))
        })
        .transpose()
}

type UpAndDown<'py> = (
    Vec<Bound<'py, PyBytes>>,
    Vec<Bound<'py, PyBytes>>,
    Bound<'py, PyBytes>,
);

/// The smallest and largest finite values of the columns, and whether all of
/// them are whole numbers. `None` when there are none.
#[pyfunction]
pub(crate) fn extent(
    py: Python<'_>,
    ys: Vec<Bound<'_, PyBytes>>,
) -> PyResult<Option<(f64, f64, bool)>> {
    let ys = ys
        .iter()
        .map(|c| floats(c.as_bytes()))
        .collect::<PyResult<Vec<_>>>()?;
    Ok(py.detach(move || {
        ys.iter()
            .flatten()
            .filter(|v| v.is_finite())
            .fold(None, |held, &v| match held {
                None => Some((v, v, v.fract() == 0.0)),
                Some((low, high, whole)) => {
                    Some((low.min(v), high.max(v), whole && v.fract() == 0.0))
                }
            })
    }))
}

/// The rows to keep so a line through them looks like the line through all
/// of them: each of `buckets` runs of rows keeps, of every column, its
/// lowest and its highest, so no peak is lost, and its first and last, so
/// the runs join where they did. `None` when all rows are few enough to draw.
#[pyfunction]
pub(crate) fn decimate<'py>(
    py: Python<'py>,
    ys: Vec<Bound<'py, PyBytes>>,
    buckets: usize,
) -> PyResult<Option<Bound<'py, PyBytes>>> {
    let ys = columns(&ys, None)?;
    let len = ys.first().map_or(0, Vec::len);
    if buckets == 0 || len <= buckets * 4 {
        return Ok(None);
    }
    let rows = py.detach(move || {
        let mut rows: Vec<u32> = Vec::with_capacity(buckets * (2 + 2 * ys.len()));
        let mut kept: Vec<usize> = Vec::new();
        for bucket in 0..buckets {
            let run = bucket * len / buckets..(bucket + 1) * len / buckets;
            kept.clear();
            kept.extend([run.start, run.end - 1]);
            for y in &ys {
                kept.extend(extremes(y, run.clone()).into_iter().flatten());
            }
            kept.sort_unstable();
            kept.dedup();
            rows.extend(kept.iter().map(|&row| row as u32));
        }
        rows
    });
    rows_to_bytes(py, &rows).map(Some)
}

/// The rows of the lowest and the highest value of `y` in `run`.
fn extremes(y: &[f64], run: Range<usize>) -> [Option<usize>; 2] {
    let (mut low, mut high) = (None, None);
    for row in run {
        let value = y[row];
        if value.is_nan() {
            continue;
        }
        if low.is_none_or(|at: usize| value < y[at]) {
            low = Some(row);
        }
        if high.is_none_or(|at: usize| value > y[at]) {
            high = Some(row);
        }
    }
    [low, high]
}

/// The rows to keep, at most `limit`, so a cloud of points looks like all of
/// them: the last one of each `group` (numbered from 0) in each cell of a
/// grid over the points (the one drawn on top). The grid is as fine as the
/// limit allows. Rows missing an `x`, a `y` or a group go. `None` when all
/// rows stay.
#[pyfunction]
pub(crate) fn thin<'py>(
    py: Python<'py>,
    x: &[u8],
    y: &[u8],
    group: &[u8],
    limit: usize,
) -> PyResult<Option<Bound<'py, PyBytes>>> {
    let (x, y, group) = (floats(x)?, floats(y)?, floats(group)?);
    if x.len() != y.len() || x.len() != group.len() {
        return Err(PyValueError::new_err("columns must have the same length"));
    }
    let rows = py.detach(move || {
        // Where each point is in the plot, from 0 to 1.
        let place = |values: &[f64]| {
            let finite = values.iter().copied().filter(|v| v.is_finite());
            let (low, high) = finite.fold((f64::INFINITY, f64::NEG_INFINITY), |(a, b), v| {
                (a.min(v), b.max(v))
            });
            let span = if high > low { high - low } else { 1.0 };
            move |v: f64| (v - low) / span
        };
        let (across, up) = (place(&x), place(&y));
        let groups = 1 + group.iter().fold(0, |most, &g| most.max(g as usize));

        let mut rows: Vec<u32> = (0..x.len() as u32)
            .rev()
            .filter(|&i| {
                let i = i as usize;
                x[i].is_finite() && y[i].is_finite() && !group[i].is_nan()
            })
            .collect();
        if rows.len() <= limit {
            rows.reverse();
            return (rows.len() < x.len()).then_some(rows);
        }
        // A finer grid than this tells apart what a screen draws as one dot.
        let mut lines = 250.0_f64;
        loop {
            // Coarser: what a cell of the finer grid dropped is dropped here too.
            let columns = (lines * 1.6).ceil();
            let cells = (columns as usize + 1) * (lines as usize + 1);
            let mut seen = vec![false; cells * groups];
            rows.retain(|&i| {
                let i = i as usize;
                let cell = (across(x[i]) * columns) as usize * (lines as usize + 1)
                    + (up(y[i]) * lines) as usize;
                !std::mem::replace(&mut seen[cell * groups + group[i] as usize], true)
            });
            if rows.len() <= limit || lines <= 2.0 {
                break;
            }
            lines = (lines * 0.8).floor();
        }
        rows.truncate(limit);
        rows.reverse();
        Some(rows)
    });
    rows.map(|rows| rows_to_bytes(py, &rows)).transpose()
}

fn rows_to_bytes<'py>(py: Python<'py>, rows: &[u32]) -> PyResult<Bound<'py, PyBytes>> {
    PyBytes::new_with(py, rows.len() * U32, |out| {
        for (to, row) in out.as_chunks_mut::<U32>().0.iter_mut().zip(rows) {
            *to = row.to_ne_bytes();
        }
        Ok(())
    })
}

/// The values of `rows` (what `decimate` and `thin` return) of each column.
#[pyfunction]
pub(crate) fn gather<'py>(
    py: Python<'py>,
    ys: Vec<Bound<'py, PyBytes>>,
    rows: &[u8],
) -> PyResult<Vec<Bound<'py, PyBytes>>> {
    let ys = columns(&ys, None)?;
    let out = ys
        .iter()
        .map(|y| {
            rows.as_chunks::<U32>()
                .0
                .iter()
                .map(|b| {
                    y.get(u32::from_ne_bytes(*b) as usize)
                        .copied()
                        .unwrap_or(f64::NAN)
                })
                .collect::<Vec<_>>()
        })
        .collect::<Vec<_>>();
    all_to_bytes(py, &out)
}

/// Adds the functions to the module.
pub(crate) fn register(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(pivot, m)?)?;
    m.add_function(wrap_pyfunction!(stack, m)?)?;
    m.add_function(wrap_pyfunction!(up_and_down, m)?)?;
    m.add_function(wrap_pyfunction!(extent, m)?)?;
    m.add_function(wrap_pyfunction!(decimate, m)?)?;
    m.add_function(wrap_pyfunction!(thin, m)?)?;
    m.add_function(wrap_pyfunction!(gather, m)?)?;
    Ok(())
}
