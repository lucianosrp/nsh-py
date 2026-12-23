"""The area chart: piled up unless told otherwise, and always from 0."""

import nsh
from nsh.testing import open

DATA = {"web": [10, 20, 30], "shop": [30, 40, 50]}


def test_series_pile_up_to_their_total():
    with open(lambda: nsh.area_chart(DATA, test_id="c"), size=(600, 400), desktop=True) as app:
        assert app.shows("80") and app.shows("0")
        app.hover("id:c-plot")
        assert app.texts()[-7:] == ["1", "web", "20", "shop", "40", "Total", "60"]


def test_or_stand_over_one_another():
    with open(
        lambda: nsh.area_chart(DATA, stacked=False, test_id="c"), size=(600, 400), desktop=True
    ) as app:
        assert app.shows("50") and not app.shows("80")
        app.hover("id:c-plot")
        assert not app.shows("Total")
