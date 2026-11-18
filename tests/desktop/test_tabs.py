"""``ster.desktop.tabs``: the rules of the window's tabs, one at a time."""

from __future__ import annotations

import pytest

from ster.desktop.tabs import HOME_LABEL, Tab, Tabs

HOME = "http://127.0.0.1:8000/"
MAP = "http://127.0.0.1:8765/views/map/"
TABS_AFTER_TWO_VIEWS = 3  # ster, the map and the timeline

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests
TIMELINE = "http://127.0.0.1:8765/views/timeline/"


def test_a_new_window_has_the_ster_tab_showing_and_not_closable() -> None:
    tabs = Tabs(HOME)

    assert tabs.tabs == (Tab(0, HOME_LABEL, HOME, closable=False),)
    assert tabs.active == tabs.tabs[0]


def test_a_new_tab_is_closable_showing_and_named_as_given() -> None:
    tabs = Tabs(HOME)

    opened = tabs.open(MAP, "Map")

    assert opened == Tab(1, "Map", MAP, closable=True)
    assert tabs.tabs[-1] == opened
    assert tabs.active == opened


def test_ids_are_never_reused_after_a_close() -> None:
    tabs = Tabs(HOME)
    first = tabs.open(MAP, "Map")
    tabs.close(first.id)

    assert tabs.open(TIMELINE, "Timeline").id == first.id + 1


@pytest.mark.parametrize(
    ("url", "label"),
    [
        ("http://127.0.0.1:8790/chat", "127.0.0.1:8790"),
        ("not a url", "not a url"),
    ],
)
def test_without_a_name_a_tab_is_named_for_its_address(url: str, label: str) -> None:
    assert Tabs(HOME).open(url).label == label


def test_opening_an_open_page_shows_its_tab_and_keeps_its_name() -> None:
    tabs = Tabs(HOME)
    first = tabs.open(MAP, "Map")
    tabs.open(TIMELINE, "Timeline")

    again = tabs.open(MAP, "Renamed")

    assert again == first
    assert tabs.active == first
    assert len(tabs.tabs) == TABS_AFTER_TWO_VIEWS


def test_activating_a_tab_shows_it_and_an_unknown_tab_is_refused() -> None:
    tabs = Tabs(HOME)
    tabs.open(MAP, "Map")

    assert tabs.activate(0) is True
    assert tabs.active.id == 0
    assert tabs.activate(99) is False
    assert tabs.active.id == 0


def test_closing_the_showing_tab_shows_the_one_to_its_left() -> None:
    tabs = Tabs(HOME)
    map_tab = tabs.open(MAP, "Map")
    timeline = tabs.open(TIMELINE, "Timeline")

    assert tabs.close(timeline.id) is True
    assert tabs.active == map_tab


def test_closing_a_showing_tab_in_the_middle_shows_its_left_neighbour_not_the_last_tab() -> None:
    tabs = Tabs(HOME)
    map_tab = tabs.open(MAP, "Map")
    tabs.open(TIMELINE, "Timeline")
    tabs.activate(map_tab.id)

    tabs.close(map_tab.id)

    assert tabs.active.id == 0


def test_closing_the_first_view_shows_ster_when_nothing_is_to_its_left_but_ster() -> None:
    tabs = Tabs(HOME)
    map_tab = tabs.open(MAP, "Map")

    tabs.close(map_tab.id)

    assert tabs.active.id == 0


def test_closing_a_tab_that_is_not_showing_leaves_the_showing_tab() -> None:
    tabs = Tabs(HOME)
    map_tab = tabs.open(MAP, "Map")
    timeline = tabs.open(TIMELINE, "Timeline")

    tabs.close(map_tab.id)

    assert tabs.active == timeline
    assert [tab.label for tab in tabs.tabs] == [HOME_LABEL, "Timeline"]


def test_the_ster_tab_and_an_unknown_tab_cannot_be_closed() -> None:
    tabs = Tabs(HOME)

    assert tabs.close(0) is False
    assert tabs.close(99) is False
    assert len(tabs.tabs) == 1
