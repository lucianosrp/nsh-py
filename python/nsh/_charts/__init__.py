"""What the charts in `nsh.components` share.

- `ticks`: round numbers and round dates for an axis;
- `series`: from any data to one column of numbers per series, again when
  the data changes;
- `colors`: which series has which colour, and the classes that paint it;
- `layout`: how much room the texts of an axis take;
- `frame`: what surrounds a plot: the legend, the tooltip, the empty state;
- `xy`: charts with an x axis (line, area, bar).

The numbers stay `bytes` of float64 all the way to the Rust side: a chart
of a million points makes no Python object per point (`src/kernels.rs`).

Maintainers own this package.
"""
