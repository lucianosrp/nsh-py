"""The split view: panes the user resizes."""

import pytest

import nsh
from nsh.testing import open

HANDLE = "role:adjustable[Resize]"


def split(*panes, **options):
    panes = panes or ("Left", "Right")
    return open(lambda: nsh.split_view(*panes, **options), size=(600, 400), desktop=True)


def test_dragging_a_handle_sets_the_sizes():
    sizes, heard = nsh.signal([200, None]), []
    with split(sizes=sizes, on_resize=heard.append) as app:
        assert app.texts() == ["Left", "Right"]
        app.drag(HANDLE, dx=50)
        assert sizes.peek() == [250, None]
        app.drag(HANDLE, dx=-900)
        assert sizes.peek() == [80, None]  # the least
        sizes.set([300, None])
        app.drag(HANDLE, dx=10)
        assert sizes.peek() == [310, None]
    assert heard == [[250, None], [80, None], [310, None]]


def test_they_share_what_is_left():
    heard = []
    with split(on_resize=heard.append, min_size=(50, 100)) as app:
        app.drag(HANDLE, dx=30)
        app.drag(HANDLE, dx=900)
    assert heard == [[330, None], [499, None]]  # the handle takes 1 of the 600


def test_the_arrow_keys_move_a_handle():
    sizes = nsh.signal([200, None])
    with split(sizes=sizes) as app:
        app.press_key("Tab")
        app.press_key("Right")
        app.press_key("Right")
        app.press_key("Left")
    assert sizes.peek() == [210, None]


def test_stacked():
    heard = []
    with split(vertical=True, sizes=(100, None), on_resize=heard.append) as app:
        app.drag(HANDLE, dy=20)
    assert heard == [[120, None]]


def test_resizing_does_not_make_the_panes_again():
    sizes, made = nsh.signal([200, None]), []

    def left():
        made.append(True)
        return nsh.text("Left")

    root = nsh.view(lambda: nsh.split_view(left(), "Right", sizes=sizes), class_="flex-1")
    with open(root, size=(600, 400), desktop=True) as app:
        app.drag(HANDLE, dx=50)
        app.drag(HANDLE, dx=50)
    assert sizes.peek() == [300, None]
    assert len(made) == 1


def test_the_app_can_put_them_back():
    sizes, heard = nsh.signal([None, None]), []
    with split(sizes=sizes, on_resize=heard.append) as app:
        app.drag(HANDLE, dx=100)
        assert sizes.peek() == [400, None]
        sizes.set([None, None])
        app.drag(HANDLE, dx=10)
        assert sizes.peek() == [310, None]
    with split(sizes=lambda: [200, None], on_resize=heard.append) as app:
        app.drag(HANDLE, dx=30)
        app.drag(HANDLE, dx=30)
    assert heard[-2:] == [[230, None], [230, None]]


def test_the_pane_that_takes_what_is_left_still_does_after_a_drag():
    sizes, width = nsh.signal([None, None]), nsh.signal(600)
    box = nsh.view(
        nsh.split_view("Left", "Right", sizes=sizes),
        class_=lambda: f"w-[{width()}px] h-[300px] flex-row",
    )
    with open(nsh.view(box), size=(1200, 400), desktop=True) as app:
        app.drag(HANDLE, dx=100)
        width.set(1000)
        app.drag(HANDLE, dx=10)
        assert sizes.peek() == [410, None]


def test_mistakes():
    with pytest.raises(ValueError, match="at least two panes, not 1"):
        nsh.split_view("alone")
    with pytest.raises(ValueError, match="has 2 panes, but 3 sizes"):
        nsh.split_view("a", "b", sizes=[1, 2, 3])
    with pytest.raises(ValueError, match="has 2 panes, but 1 min_size"):
        nsh.split_view("a", "b", min_size=[1])
