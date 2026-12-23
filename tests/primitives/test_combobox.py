"""The combobox: choosing by typing."""

import nsh
from nsh.testing import open

COUNTRIES = ["Austria", "France", "Greece", "Italy", "Japan"]


def combobox(*args, **options):
    options = {"options": COUNTRIES, "placeholder": "Country", "test_id": "box", **options}
    return nsh.combobox(*args, **options)


def test_typing_filters_and_choosing_sets_the_signal():
    country, chosen = nsh.signal("France"), []
    with open(lambda: combobox(country, on_change=chosen.append), desktop=True) as app:
        assert app.value("id:box") == "France"
        app.type_text("id:box", "GRE")
        assert app.shows("Greece") and not app.shows("Italy")
        app.press("Greece")
        app.wait_gone("text:✓")  # the list closes
        assert app.value("id:box") == "Greece"
        country.set("Japan")
        app.wait_for("text:Japan")
        assert app.value("id:box") == "Japan"
    assert chosen == ["Greece"]


def test_the_keys_choose_too():
    country = nsh.signal(None)
    with open(lambda: combobox(country), desktop=True) as app:
        app.type_text("id:box", "a")
        app.press_key("Down")
        app.press_key("Enter")
        assert country.peek() == "France"


def test_what_matches_nothing_says_so():
    with open(lambda: combobox(empty="No such country"), desktop=True) as app:
        app.type_text("id:box", "xyz")
        assert app.shows("No such country")


def test_several():
    countries = nsh.signal(["Japan"])
    with open(lambda: combobox(countries, multiple=True), desktop=True) as app:
        assert app.shows("Japan")
        app.press("id:box")
        assert app.shows("✓")
        app.press("Italy")  # the list stays open
        app.press("Austria")
        assert countries.peek() == ["Japan", "Italy", "Austria"]
        app.press_key("Escape")
        app.wait_gone("text:Greece")
        assert [t for t in app.texts() if t in COUNTRIES] == ["Japan", "Italy", "Austria"]
        app.press("role:button[Remove Japan]")
        assert countries.peek() == ["Italy", "Austria"]


def test_chips_take_the_place_of_the_placeholder():
    countries = nsh.signal([])
    placeholder = combobox(countries, multiple=True).props["placeholder"]
    assert placeholder() == "Country"
    countries.set(["Japan"])
    assert placeholder() == ""


def test_several_start_from_nothing():
    chosen = []
    with open(lambda: combobox(multiple=True, on_change=chosen.append), desktop=True) as app:
        app.press("id:box")
        app.press("Italy")
        app.press("Italy")
    assert chosen == [["Italy"], []]


def test_clearing():
    country = nsh.signal("Italy")
    with open(lambda: combobox(country, clearable=True), desktop=True) as app:
        app.press("role:button[Clear]")
        assert country.peek() is None
        assert app.value("id:box") == ""


def test_a_callable_is_controlled():
    asked = []
    with open(lambda: combobox(lambda: "Italy", on_change=asked.append), desktop=True) as app:
        app.press("id:box")
        app.press("Japan")
        app.wait_gone("text:Japan")
        assert asked == ["Japan"]
        assert app.value("id:box") == "Italy"


def test_several_go_on_from_what_the_app_kept():
    countries, asked = nsh.signal(["Italy", "Japan"]), []

    def at_most_two(now):
        asked.append(now)
        countries.set(now[:2])

    box = combobox(countries, multiple=True, on_change=at_most_two)
    with open(box, desktop=True) as app:
        app.press("id:box")
        app.press("Greece")
        app.press("France")
        app.press("Greece")
    assert asked == [["Italy", "Japan", name] for name in ("Greece", "France", "Greece")]


def test_a_refused_choice_can_be_made_again():
    asked = []
    with open(lambda: combobox(lambda: "Italy", on_change=asked.append), desktop=True) as app:
        for _ in range(2):
            app.press("id:box")
            app.press("Japan")
            app.wait_gone("text:Japan")
    assert asked == ["Japan", "Japan"]


def test_options_follow_a_signal_and_can_be_many():
    options = nsh.signal(["One"])
    with open(lambda: combobox(options=options), desktop=True) as app:
        options.set([f"Row {i}" for i in range(20_000)])
        app.type_text("id:box", "19999")
        app.press("Row 19999")
        assert app.value("id:box") == "Row 19999"


def test_disabled():
    with open(lambda: combobox("Italy", disabled=True), desktop=True) as app:
        app.press_key("Down")
        assert app.texts() == ["▾"]
    off = nsh.signal(True)
    with open(lambda: combobox(["Italy"], multiple=True, disabled=off), desktop=True) as app:
        assert app.texts() == ["Italy", "▾"]  # and no ✕ to take it away
        off.set(False)
        app.wait_for("✕")
        app.press("role:button[Remove Italy]")
        assert not app.shows("Italy")
