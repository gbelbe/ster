"""What the TUI offers the user today: its keys, its actions and its context menus.

A characterisation test. The menu bar will be generated from one catalog of actions; this
file fixes what exists now, so every later step can show it changed nothing the user sees
(or change this file on purpose, in the same commit as the feature).
"""

from __future__ import annotations

from textual.app import App

from ster.tui import edits
from ster.tui.app import OntologyApp

# (keys, action, label in the footer, shown in the footer): the footer keeps the main keys;
# the menu bar lists the rest
KEYS = [
    ("slash,divide", "command_palette", "Search", True),
    ("full_stop", "context_menu", "Actions", True),
    ("f10", "menu_bar", "Menu", True),
    ("E", "expand_all", "Expand all", False),
    ("c", "collapse_all", "Collapse", False),
    ("g", "open_graph", "GraphView", True),
    ("s", "open_query", "SPARQL", False),
    ("a", "open_agent", "Agent", True),
    ("e", "open_editor", "Editor", True),
    ("t", "open_timeline", "Timeline", True),
    ("m", "open_map", "Map", True),
    ("d", "cycle_theme", "Theme", False),
    ("r", "toggle_source", "Source", False),
    ("o", "open_files", "Open file", False),
    ("f", "working_file", "Files", False),
    ("R", "refetch", "Re-fetch", False),
    ("comma", "open_config", "Config", False),
    ("question_mark", "help", "Help", True),
    ("exclamation_mark", "problems", "Problems", False),
    ("ctrl+c,super+c", "copy", "Copy", False),
    ("escape", "clear_text_selection", "", False),
    ("q", "quit", "Quit", True),
    ("alt+f,ctrl+right", "menu('File')", "", False),
    ("alt+v", "menu('View')", "", False),
    ("alt+e", "menu('Explore')", "", False),
    ("alt+c", "menu('Check')", "", False),
    ("alt+s", "menu('Settings')", "", False),
    ("alt+h", "menu('Help')", "", False),
]

# The methods ster adds to the app, beyond the ones Textual brings (quit, command_palette, ...).
ACTIONS = [
    "clear_saved_graphs",
    "clear_text_selection",
    "collapse_all",
    "context_menu",
    "copy",
    "create_ci_workflow",
    "cycle_theme",
    "expand_all",
    "help",
    "lsp_setup",
    "menu",
    "menu_bar",
    "open_agent",
    "open_config",
    "open_editor",
    "open_endpoint",
    "open_files",
    "open_graph",
    "open_map",
    "open_query",
    "open_timeline",
    "problems",
    "refetch",
    "save_copy",
    "toggle_source",
    "working_file",
]

RENAME_URI = "✎ Rename URI…"
DELETE = "⊘ Delete…"
OPEN_GRAPH = "⊙ Open graph"
ADD_RELATED = "~ Add related…"
MOVE_PARENT = "↷ Move under a different parent…"
TAG_INDIVIDUALS = "🏷 Tag individuals…"

CONTEXT_MENUS = {
    "class": [
        ("✎ Edit class…", "edit_class"),
        ("↓ Add subclass", "new_subclass"),
        ("+ Add individual", "add_individual"),
        ("↑ Add superclass…", "link_superclass"),
        ("↷ Move under a different superclass…", "move_class"),
        ("⇢ Change to individual", "class_to_individual"),
        (OPEN_GRAPH, "view_focused_graph"),
        (DELETE, "delete_class"),
    ],
    "individual": [
        ("✎ Edit individual…", "edit_individual"),
        ("+ Add class membership…", "add_ind_type"),
        ("🏷 Tag with concept…", "tag_concept"),
        ("+ Add property value…", "add_prop_value"),
        ("⇢ Change to class", "individual_to_class"),
        (RENAME_URI, "rename"),
        ("⊘ Delete", "delete_individual"),
    ],
    "property": [
        ("→ Add domain class…", "add_prop_domain"),
        ("→ Add range class…", "add_prop_range"),
        ("◆ Enforce with SHACL rule", "enforce_shacl"),
        ("◇ Remove SHACL rule", "unenforce_shacl"),
        (RENAME_URI, "rename"),
        (DELETE, "delete_property"),
    ],
    "concept": [
        ("+ Add narrower", "add_narrower"),
        (ADD_RELATED, "add_related"),
        (MOVE_PARENT, "move"),
        (TAG_INDIVIDUALS, "tag_individuals"),
        ("⬆ Promote to class…", "promote"),
        (RENAME_URI, "rename"),
        (DELETE, "delete"),
    ],
    "linked": [
        ("+ Add narrower", "add_narrower"),
        (ADD_RELATED, "add_related"),
        (MOVE_PARENT, "move"),
        (TAG_INDIVIDUALS, "tag_individuals"),
        ("⊗ Unlink from class", "unlink"),
        (OPEN_GRAPH, "view_focused_graph"),
        (RENAME_URI, "rename"),
        (DELETE, "delete"),
    ],
    "promoted": [
        ("✎ Edit class…", "edit_class"),
        ("↓ Add subclass", "new_subclass"),
        ("+ Add narrower concept", "add_narrower"),
        ("+ Add individual", "add_individual"),
        (ADD_RELATED, "add_related"),
        (MOVE_PARENT, "move"),
        (TAG_INDIVIDUALS, "tag_individuals"),
        ("⬇ Demote to concept", "demote"),
        (OPEN_GRAPH, "view_focused_graph"),
        (DELETE, "delete"),
    ],
    "scheme": [
        ("➕ Add top concept", "add_top_concept"),
        (RENAME_URI, "rename"),
        (DELETE, "delete_scheme"),
    ],
}


def test_the_keys_are_the_ones_the_footer_and_help_show_today() -> None:
    bindings = [(b.key, b.action, b.description, b.show) for b in OntologyApp.BINDINGS]

    assert bindings == KEYS


def test_the_actions_ster_adds_to_the_app_are_these() -> None:
    added = sorted(
        name.removeprefix("action_")
        for name in dir(OntologyApp)
        if name.startswith("action_") and not hasattr(App, name)
    )

    assert added == ACTIONS


def test_every_key_runs_an_action_the_app_has() -> None:
    known = set(ACTIONS) | {"quit", "command_palette"}

    assert {action.split("(")[0] for _keys, action, _label, _shown in KEYS} <= known


def test_the_context_menus_offer_these_entries_by_kind() -> None:
    offered = {kind: edits.context_actions(kind) for kind in CONTEXT_MENUS}

    assert offered == CONTEXT_MENUS


def test_a_kind_with_no_menu_offers_nothing() -> None:
    assert edits.context_actions("section") == []
