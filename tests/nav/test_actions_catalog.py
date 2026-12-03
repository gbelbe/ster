"""The catalog of keyed actions: what it promises everything that reads it."""

from __future__ import annotations

from textual.app import App

from ster.nav.actions import (
    ACTIONS,
    DEFAULT_UNAVAILABLE,
    FOOTER_LIMIT,
    WHEN_UNAVAILABLE,
    ActionSpec,
    Menu,
    duplicate_keys,
    footer_specs,
    key_label,
    menu_entries,
    shortcut_rows,
    unavailable_reason,
)
from ster.tui.app import OntologyApp

TEXTUAL_OWN = {"quit", "command_palette"}  # Textual supplies these action methods


def _method(spec: ActionSpec) -> str:
    """The app method behind a spec: its id, without the argument a menu key carries."""
    return spec.id.split("(")[0]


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
        if spec.id not in TEXTUAL_OWN and not hasattr(OntologyApp, f"action_{_method(spec)}")
    ]

    assert missing == []


def test_every_action_ster_adds_to_the_app_has_a_spec() -> None:
    added = {
        name.removeprefix("action_")
        for name in dir(OntologyApp)
        if name.startswith("action_") and not hasattr(App, name)
    }

    assert added - {_method(spec) for spec in ACTIONS} == set()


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

    assert bound == [(s.keys, s.id, s.footer, s.in_footer, s.priority) for s in ACTIONS if s.keys]


def test_the_footer_shows_the_main_keys_in_this_order() -> None:
    assert [spec.id for spec in footer_specs()] == [
        "command_palette",
        "context_menu",
        "menu_bar",
        "open_graph",
        "open_agent",
        "open_editor",
        "open_timeline",
        "open_map",
        "help",
        "quit",
    ]
    assert len(footer_specs()) <= FOOTER_LIMIT


def test_footer_specs_keep_only_what_is_flagged() -> None:
    shown = ActionSpec("a", "A", "a", footer="A", in_footer=True)
    hidden = ActionSpec("b", "B", "b", footer="B")

    assert footer_specs((hidden, shown)) == [shown]


def test_the_shortcut_rows_group_keyed_entries_by_menu_in_bar_order() -> None:
    specs = (
        ActionSpec("a", "Alpha", "a", Menu.VIEW),
        ActionSpec("b", "Beta", "full_stop", Menu.FILE),
        ActionSpec("c", "Gamma", "", Menu.FILE),
        ActionSpec("d", "Delta", "d", None),
    )

    assert shortcut_rows(specs) == [(Menu.FILE, [(".", "Beta")]), (Menu.VIEW, [("a", "Alpha")])]


def test_key_labels_read_as_a_person_would_type_them() -> None:
    assert [
        key_label(k) for k in ("slash,divide", "full_stop", "f10", "comma", "ctrl+c,super+c", "e")
    ] == [
        "/",
        ".",
        "F10",
        ",",
        "ctrl+c",
        "e",
    ]


def test_menu_entries_keep_the_catalog_order() -> None:
    assert [spec.id for spec in menu_entries(Menu.FILE)] == [
        "open_files",
        "open_endpoint",
        "working_file",
        "refetch",
        "save_copy",
        "quit",
    ]


def test_a_reason_is_only_given_for_an_action_that_exists() -> None:
    assert set(WHEN_UNAVAILABLE) <= {spec.id for spec in ACTIONS}


def test_an_entry_with_no_special_reason_gets_the_general_one() -> None:
    assert unavailable_reason("expand_all") == DEFAULT_UNAVAILABLE
    assert unavailable_reason("open_agent") == WHEN_UNAVAILABLE["open_agent"]


def test_each_menu_opens_on_its_own_first_letter() -> None:
    letters = [menu.mnemonic for menu in Menu]

    assert letters == ["f", "v", "e", "c", "s", "h"]
    assert len(set(letters)) == len(letters)


def test_the_menu_letters_are_alt_keys_in_the_catalog() -> None:
    keys = {spec.id: spec.keys for spec in ACTIONS if spec.id.startswith("menu(")}

    assert keys == {
        f"menu({menu.value!r})": f"alt+{menu.mnemonic}"
        + (",ctrl+right" if menu is Menu.FILE else "")
        for menu in Menu
    }


def test_option_f_reaches_the_file_menu_because_terminals_send_it_as_ctrl_right() -> None:
    from textual._xterm_parser import (
        XTermParser,  # noqa: PLC0415  # what a terminal's Option+F becomes
    )

    sent = [event.key for event in XTermParser(debug=False).feed("\x1bf")]

    assert sent == ["ctrl+right"]
    assert "ctrl+right" in next(spec.keys for spec in ACTIONS if spec.id == "menu('File')").split(
        ","
    )
