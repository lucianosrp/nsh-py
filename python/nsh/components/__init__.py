"""Components: styled building blocks written in Python only.

Each module composes primitives (`nsh.primitives`) and Tailwind classes;
no Rust needed. To add one: `components/<name>.py`, export it here and in
`nsh/__init__.py`, and test it in `tests/components/test_<name>.py`.
See CONTRIBUTING.md ("Add a component").
"""

from nsh.components.alert import alert
from nsh.components.area_chart import area_chart
from nsh.components.avatar import avatar
from nsh.components.badge import badge
from nsh.components.bar_chart import bar_chart
from nsh.components.button import button
from nsh.components.card import card
from nsh.components.field import field
from nsh.components.line_chart import line_chart
from nsh.components.metric import metric
from nsh.components.pie_chart import pie_chart
from nsh.components.scatter_chart import scatter_chart
from nsh.components.separator import separator
from nsh.components.skeleton import skeleton
from nsh.components.table import table
from nsh.components.toast import Toast, toast

__all__ = [
    "Toast",
    "alert",
    "area_chart",
    "avatar",
    "bar_chart",
    "badge",
    "button",
    "card",
    "field",
    "line_chart",
    "metric",
    "pie_chart",
    "scatter_chart",
    "separator",
    "skeleton",
    "table",
    "toast",
]
