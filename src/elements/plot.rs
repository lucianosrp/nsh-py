//! `plot`: the drawing every chart of `nsh` is made of. nsh-base draws
//! the marks, follows the pointer and runs the motion.
//!
//! Python hands over a *figure* (columns of numbers and the marks that draw
//! them) when the data changes, and the *axes* (domains and ticks, which
//! depend on the room there is) when that or the size does. Nothing calls
//! Python per point, and moving the pointer calls it once per new row.

use std::{cell::Cell, rc::Rc};

use nsh_base::plot::{
    AppearKey, AreaY0, AxisPlacement, BandScale, BarBase, BarCornerRadii, Curve, DotRadius,
    PlotAccessibilityValue, PlotMotion, RadiusScale, Scale, SliceClass, TickFormat,
    TooltipPlacement, area, bar, dot, grid, line, pie, plot, plot_axis,
};
use nsh_core::{
    element::{
        DefiniteLength, Easing, Reactive, RowAccessor, RowText, Rows, Spring, Timing, measure_text,
    },
    prelude::*,
};
use pyo3::{
    exceptions::PyValueError,
    prelude::*,
    pybacked::{PyBackedBytes, PyBackedStr},
    types::PyDict,
};

use crate::{bridge, kernels, props, tree};

/// What is drawn: `nsh.primitives.plot.Figure`.
#[derive(FromPyObject)]
struct PyFigure {
    columns: Vec<PyBackedBytes>,
    x: Option<usize>,
    marks: Vec<Mark>,
}

/// One layer of it: `nsh.primitives.plot.Mark`. Columns go by number.
#[derive(Clone, PartialEq, FromPyObject)]
struct Mark {
    kind: String,
    y: usize,
    base: Option<usize>,
    size: Option<usize>,
    stack: Option<String>,
    class_: String,
    fill_class: Option<String>,
    dot_class: Option<String>,
    row_classes: Option<Vec<String>>,
    labels: Option<Vec<String>>,
    curve: String,
    radii: (f32, f32, f32, f32),
    inner_radius: f32,
}

#[derive(Clone, Default, PartialEq)]
struct Figure {
    rows: Rows,
    x: Option<usize>,
    marks: Vec<Mark>,
}

/// Where values go: `nsh.primitives.plot.Axis`.
#[derive(Clone, PartialEq, FromPyObject)]
struct Axis {
    scale: String,
    domain: Option<(f64, f64)>,
    ticks: Vec<(f64, String)>,
    grid: bool,
    gap: f32,
    max_band: Option<f32>,
}

/// `nsh.primitives.plot.Axes`: both, and the room their labels take.
#[derive(Clone, PartialEq, FromPyObject)]
struct Axes {
    x: Axis,
    y: Axis,
    left: f32,
    right: f32,
    top: f32,
    bottom: f32,
}

pub(super) fn build(
    _py: Python<'_>,
    props: &Bound<'_, PyDict>,
    children: &Bound<'_, PyAny>,
) -> PyResult<AnyElement> {
    let handler = |name: &str| -> PyResult<Option<Rc<Py<PyAny>>>> {
        Ok(props::get(props, name)?.map(|f| Rc::new(f.unbind())))
    };
    let needed = |name: &str| {
        handler(name)?.ok_or_else(|| PyValueError::new_err(format!("plot needs {name}")))
    };
    let figure = figure_memo(needed("figure")?);
    let size = signal(None::<(f32, f32)>);
    let axes = axes_memo(needed("axes")?, size);
    let interactive =
        props::get(props, "interactive")?.is_none_or(|v| v.is_truthy().unwrap_or(true));
    let animate = props::get(props, "animate")?.is_none_or(|v| v.is_truthy().unwrap_or(true));
    let at_pointer = props::get(props, "tooltip")?
        .is_some_and(|v| v.extract::<String>().is_ok_and(|v| v == "pointer"));
    let on_hover = handler("on_hover")?;
    let on_press = handler("on_press_row")?;
    let value = handler("accessibility_value")?;
    let label = match props::get(props, "accessibility_label")? {
        Some(label) => props::string(&label)?.map(Some),
        None => Reactive::Static(None),
    };
    let cross_line = props::optional_string(props, "cross_line_class")?;
    let grid_class = props::optional_string(props, "grid_class")?;
    let tick_class = props::optional_string(props, "tick_class")?;
    let tooltip = children.clone().unbind();
    let test_id = props::get(props, "test_id")?
        .map(|id| id.extract::<String>())
        .transpose()?;
    let hovered = Rc::new(Cell::new(None::<u32>));

    let drawn = {
        let hovered = hovered.clone();
        // Not before the size is known: the first ticks would be a guess.
        when(
            move || size.with(Option::is_some),
            move || {
                let hovered = hovered.clone();
                let mut el = plot()
                    .absolute()
                    .left(move || inset(axes, |a| a.left))
                    .right(move || inset(axes, |a| a.right))
                    .top(move || inset(axes, |a| a.top))
                    .bottom(move || inset(axes, |a| a.bottom))
                    .data(move || figure.with(|f| f.rows.clone()))
                    .x(move || figure.with(|f| f.x.map(column)))
                    .x_scale(move || axes.with(|a| a.as_ref().map(|a| scale(&a.x))))
                    .y_scale(move || axes.with(|a| a.as_ref().map(|a| scale(&a.y))))
                    .align_ticks(false)
                    .interactive(interactive)
                    .cross_line_class(cross_line.clone())
                    .tooltip_placement(if at_pointer {
                        TooltipPlacement::Pointer
                    } else {
                        TooltipPlacement::Top
                    })
                    .tooltip_offset(Points(if at_pointer { 12.0 } else { 4.0 }))
                    .accessibility_label(label.clone());
                if animate {
                    el = el.motion(motion()).appear_generation(AppearKey::from(0));
                }
                if let Some(f) = value.clone() {
                    el = el.accessibility_value(move || spoken(&f));
                }
                let on_hover = on_hover.clone();
                el = el.on_hover_change(move |row: &Option<u32>| {
                    hovered.set(*row);
                    if let Some(f) = &on_hover {
                        bridge::emit(f, (*row,));
                    }
                });
                if interactive {
                    let content =
                        bridge::call(|py| tree::children(py, tooltip.bind(py))).unwrap_or_default();
                    for child in content {
                        el = el.tooltip_content(child);
                    }
                }
                let on_x = computed(move || axes.with(|a| lines(a.as_ref().map(|a| &a.x))));
                let on_y = computed(move || axes.with(|a| lines(a.as_ref().map(|a| &a.y))));
                let marks = computed(move || figure.with(|f| f.marks.clone()));
                el.child(
                    grid()
                        .x(move || Some(on_x.get()))
                        .y(move || Some(on_y.get()))
                        .app_class(grid_class.clone()),
                )
                .child(dynamic(move || {
                    marks.get().iter().filter_map(mark).collect::<Vec<_>>()
                }))
                .child(axis(
                    axes,
                    |a| &a.x,
                    AxisPlacement::Bottom,
                    tick_class.clone(),
                ))
                .child(axis(
                    axes,
                    |a| &a.y,
                    AxisPlacement::Left,
                    tick_class.clone(),
                ))
                .children(test_id.as_deref().map(props::probe))
            },
        )
    };

    let class = props::optional_string(props, "class_")?;
    let mut root = view()
        .app_class(class)
        .on_layout(move |b: &Bounds<Points>| {
            let now = (b.size.width.0, b.size.height.0);
            if now.0 > 0.0 && now.1 > 0.0 && size.get_untracked() != Some(now) {
                size.set(Some(now));
            }
        });
    if let Some(f) = on_press {
        root = root.on_press(move || {
            if let Some(row) = hovered.get() {
                bridge::emit(&f, (row,));
            }
        });
    }
    Ok(root.child(drawn).into_element())
}

fn figure_memo(f: Rc<Py<PyAny>>) -> Memo<Figure> {
    computed(move || {
        bridge::call(|py| {
            let made: PyFigure = f.bind(py).call0()?.extract()?;
            let columns = made
                .columns
                .iter()
                .map(|c| kernels::floats(c))
                .collect::<PyResult<Vec<_>>>()?;
            let len = columns.first().map_or(0, Vec::len);
            let named = columns.into_iter().enumerate().map(|(i, c)| (key(i), c));
            Ok(Figure {
                rows: Rows::from_columns(len, named),
                x: made.x,
                marks: made.marks,
            })
        })
        .unwrap_or_default()
    })
}

fn axes_memo(f: Rc<Py<PyAny>>, size: Signal<Option<(f32, f32)>>) -> Memo<Option<Axes>> {
    computed(move || {
        let size = size.get()?;
        bridge::call(|py| f.bind(py).call1(size)?.extract())
    })
}

fn key(column: usize) -> SharedString {
    format!("{column}").into()
}

fn column(column: usize) -> RowAccessor {
    RowAccessor::key(key(column))
}

fn inset(axes: Memo<Option<Axes>>, side: fn(&Axes) -> f32) -> Length {
    Length::from(px(axes.with(|a| a.as_ref().map_or(0.0, side))))
}

fn scale(axis: &Axis) -> Scale {
    match axis.scale.as_str() {
        "band" => Scale::Band({
            let mut bands = BandScale::default();
            bands.padding_inner = Percentage(axis.gap);
            bands.padding_outer = Percentage(axis.gap / 2.0);
            bands.group_padding = Percentage(0.1);
            bands.max_band_width = axis.max_band.map(Points);
            bands
        }),
        _ => Scale::Linear {
            domain: axis.domain.map(|(low, high)| [low, high]),
            reverse: false,
        },
    }
}

/// Where the grid lines of `axis` go.
fn lines(axis: Option<&Axis>) -> Vec<f64> {
    axis.filter(|a| a.grid)
        .map(|a| a.ticks.iter().map(|t| t.0).collect())
        .unwrap_or_default()
}

/// The labels along one edge.
fn axis(
    axes: Memo<Option<Axes>>,
    of: fn(&Axes) -> &Axis,
    placement: AxisPlacement,
    class: Reactive<Option<SharedString>>,
) -> impl IntoElement {
    let ticks = computed(move || {
        axes.with(|a| a.as_ref().map(|a| of(a).ticks.clone()))
            .unwrap_or_default()
    });
    // Its margin is the labels' distance from the plot.
    let gap = match placement {
        AxisPlacement::Left => "pr-2",
        _ => "pt-2",
    };
    plot_axis()
        .placement(placement)
        .tick_values(move || Some(ticks.with(|t| t.iter().map(|t| t.0).collect::<Vec<_>>())))
        .format(move || {
            let texts: Vec<SharedString> =
                ticks.with(|t| t.iter().map(|t| t.1.clone().into()).collect());
            Some(TickFormat::from_fn(move |_, i| {
                texts.get(i).cloned().unwrap_or_default()
            }))
        })
        .label_class(class.map(move |class| {
            Some(format!("{gap} {}", class.as_deref().unwrap_or_default()).into())
        }))
}

fn mark(mark: &Mark) -> Option<AnyElement> {
    let y = column(mark.y);
    let class = Some(SharedString::from(mark.class_.clone()));
    let dot_class = mark.dot_class.clone().map(SharedString::from);
    let curve = match mark.curve.as_str() {
        "smooth" => Curve::Natural,
        "step" => Curve::StepAfter,
        _ => Curve::Linear,
    };
    Some(match mark.kind.as_str() {
        "line" => line()
            .y(y)
            .curve(curve)
            .hover_dot_class(dot_class)
            .app_class(class)
            .into_element(),
        "area" => {
            let mut el = area()
                .y1(y)
                .curve(curve)
                .hover_dot_class(Some("hidden".into()))
                .app_class(class);
            if let Some(base) = mark.base {
                el = el.y0(AreaY0::from(column(base)));
            }
            if let Some(fill) = &mark.fill_class {
                el = el.background_class(Some(fill.clone().into()));
            }
            el.into_element()
        }
        "bar" => {
            let (top_left, top_right, bottom_right, bottom_left) = mark.radii;
            let mut radii = BarCornerRadii::default();
            radii.top_left = Points(top_left);
            radii.top_right = Points(top_right);
            radii.bottom_right = Points(bottom_right);
            radii.bottom_left = Points(bottom_left);
            let mut el = bar()
                .value(y)
                .corner_radii(radii)
                .inactive_opacity(Some(Percentage(0.45)))
                .app_class(class);
            if let Some(base) = mark.base {
                el = el.base(BarBase::from(column(base)));
            }
            if let Some(stack) = &mark.stack {
                el = el.stack(Some(stack.clone().into()));
            }
            if let Some(labels) = mark.labels.clone() {
                el = el
                    .label(Some(RowText::from_fn(move |row| {
                        labels.get(row).cloned().unwrap_or_default().into()
                    })))
                    .label_class(dot_class);
            }
            el.into_element()
        }
        "dot" => {
            let mut el = dot()
                .value(y)
                .hit_radius(Points(12.0))
                .hover_dot_class(dot_class)
                .app_class(class);
            el = match mark.size {
                Some(size) => el
                    .r(DotRadius::from(column(size)))
                    .r_scale(Some(RadiusScale::new(Points(3.0), Points(24.0)))),
                None => el.r(DotRadius::from(Points(4.0))),
            };
            el.into_element()
        }
        "pie" => {
            let classes = mark.row_classes.clone().unwrap_or_default();
            pie()
                .value(y)
                .inner_radius(DefiniteLength::Fraction(Percentage(mark.inner_radius)))
                .outer_radius(DefiniteLength::Fraction(Percentage(0.96)))
                .slice_class(Some(SliceClass::from_fn(move |row| {
                    classes.get(row).cloned().unwrap_or_default().into()
                })))
                .hover_lift(Points(4.0))
                .hover_dim(Percentage(0.45))
                .app_class(class)
                .into_element()
        }
        _ => return None,
    })
}

/// The width of the widest of `texts` on one line, in points, at the font
/// size `size`: what an axis makes room for. Only the engine can measure;
/// anywhere else it is a guess.
#[pyfunction]
pub(crate) fn text_width(texts: Vec<PyBackedStr>, size: f32) -> f32 {
    if !bridge::in_engine() {
        let longest = texts.iter().map(|t| t.chars().count()).max();
        return longest.unwrap_or(0) as f32 * size * 0.55;
    }
    let font = format!("{size}px system-ui");
    texts
        .iter()
        .map(|text| measure_text(&font, text).0)
        .fold(0.0, f32::max)
        .ceil()
}

/// What a screen reader says of the row under the pointer.
fn spoken(f: &Py<PyAny>) -> Option<PlotAccessibilityValue> {
    let text = bridge::call(|py| f.bind(py).call0()?.extract::<Option<String>>()).flatten()?;
    let value = PlotAccessibilityValue {
        text: Some(text.into()),
        ..Default::default()
    };
    Some(value)
}

/// Quick enough not to be waited for. NSH drops it all when the user asks
/// for reduced motion.
fn motion() -> PlotMotion {
    PlotMotion {
        pointer: Some(Spring {
            stiffness: 380.0,
            damping: 36.0,
            ..Spring::default()
        }),
        enter: Some(Timing::new(80.0, Easing::EaseOut)),
        exit: Some(Timing::new(120.0, Easing::EaseOut)),
        appear: Some(Timing::new(500.0, Easing::EaseInOut)),
        update: Some(Timing::new(250.0, Easing::EaseInOut)),
    }
}
