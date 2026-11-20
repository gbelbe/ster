"""The catalog of keyed actions: what it promises everything that reads it."""

from __future__ import annotations

from textual.app import App

from ster.nav.actions import ACTIONS, ActionSpec, Menu, duplicate_keys
from ster.tui.app import OntologyApp

TEXTUAL_OWN = {"quit", "command_palette"}  # Textual supplies these action methods


def test_no_key_means_two_things() -> None:
    assert duplicate_keys() == []


def test_a_key_claimed_twice_is_reported_once_and_sorted() -> None:
    specs = (
        ActionSpec("one", "One", "x,b"),
        ActionSpec("two", "Two", "b"),
        ActionSpec("three", "Three", "x,a"),
        ActionSpec("four", "Four", "a"),
    )

    assert duplicate_keys(specs) == ["a", "b", "x"]


def test_distinct_keys_are_not_reported() -> None:
    assert duplicate_keys((ActionSpec("one", "One", "x"), ActionSpec("two", "Two", "y,z"))) == []


def test_every_spec_has_an_action_method_on_the_app() -> None:
    missing = [
        spec.id
        for spec in ACTIONS
        if spec.id not in TEXTUAL_OWN and not hasattr(OntologyApp, f"action_{spec.id}")
    ]

    assert missing == []


def test_every_action_ster_adds_to_the_app_has_a_spec() -> None:
    added = {
        name.removeprefix("action_")
        for name in dir(OntologyApp)
        if name.startswith("action_") and not hasattr(App, name)
    }

    assert added - {spec.id for spec in ACTIONS} == set()


def test_each_action_is_declared_once() -> None:
    ids = [spec.id for spec in ACTIONS]

    assert len(ids) == len(set(ids))


def test_a_spec_the_footer_shows_has_a_footer_word() -> None:
    assert [spec.id for spec in ACTIONS if spec.in_footer and not spec.footer] == []


def test_a_spec_in_a_menu_has_a_label() -> None:
    assert [spec.id for spec in ACTIONS if spec.menu and not spec.label] == []


def test_the_menus_come_in_the_order_the_bar_shows_them() -> None:
    assert [menu.value for menu in Menu] == ["File", "View", "Explore", "Check", "Settings", "Help"]


def test_the_app_binds_each_spec_with_its_keys_footer_word_and_priority() -> None:
    bound = [(b.key, b.action, b.description, b.show, b.priority) for b in OntologyApp.BINDINGS]

    assert bound == [(s.keys, s.id, s.footer, s.in_footer, s.priority) for s in ACTIONS]
