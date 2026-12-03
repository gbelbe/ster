"""Every action the TUI offers with a key: one declaration, read by everything that lists them.

The key bindings, and later the menu bar, the footer and the help screen, are built from
``ACTIONS``. Adding a feature means adding a spec here; nothing else lists keys by hand.
This module is plain data and imports nothing from the toolkit that draws the screen.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Menu(StrEnum):
    """The menus of the menu bar, in the order they appear."""

    FILE = "File"
    VIEW = "View"
    EXPLORE = "Explore"
    CHECK = "Check"
    SETTINGS = "Settings"
    HELP = "Help"

    @property
    def mnemonic(self) -> str:
        """The letter that opens this menu: the first of its title, underlined in the bar."""
        return self.value[0].lower()


@dataclass(frozen=True)
class ActionSpec:
    """One thing the user can do from the keyboard.

    Entries show in a menu in the order they are listed here.
    ``id`` is the app's action name (the ``action_<id>`` method). ``label`` is how the menu
    names it. ``footer`` is the short word the footer shows; ``in_footer`` says whether the
    footer shows it at all. ``menu`` is ``None`` for keys that belong to no menu (copy, escape).
    """

    id: str
    label: str
    keys: str
    menu: Menu | None = None
    footer: str = ""
    in_footer: bool = False
    priority: bool = False


ACTIONS: tuple[ActionSpec, ...] = (
    ActionSpec("command_palette", "Search…", "slash,divide", Menu.VIEW, "Search", True),
    ActionSpec(
        "context_menu", "Actions for the selected item…", "full_stop", Menu.VIEW, "Actions", True
    ),
    ActionSpec("menu_bar", "Menu", "f10", None, "Menu", True),
    ActionSpec("expand_all", "Expand all", "E", Menu.VIEW, "Expand all"),
    ActionSpec("collapse_all", "Collapse all", "c", Menu.VIEW, "Collapse"),
    # The footer shows these in this order: graph, agent, editor, timeline, map.
    ActionSpec("open_graph", "Graph", "g", Menu.EXPLORE, "GraphView", True),
    ActionSpec("open_query", "Query (SPARQL)", "s", Menu.EXPLORE, "SPARQL"),
    ActionSpec("open_agent", "Ask the agent", "a", Menu.EXPLORE, "Agent", True),
    ActionSpec("open_editor", "Open folder in editor", "e", Menu.EXPLORE, "Editor", True),
    ActionSpec("open_timeline", "Timeline", "t", Menu.EXPLORE, "Timeline", True),
    ActionSpec("open_map", "Map", "m", Menu.EXPLORE, "Map", True),
    ActionSpec("cycle_theme", "Theme", "d", Menu.VIEW, "Theme"),
    ActionSpec("toggle_source", "Overview / Source", "r", Menu.VIEW, "Source"),
    ActionSpec("open_files", "Open file…", "o", Menu.FILE, "Open file"),
    ActionSpec("open_endpoint", "Open endpoint…", "", Menu.FILE),
    ActionSpec("working_file", "Files…", "f", Menu.FILE, "Files"),
    ActionSpec("refetch", "Re-fetch from endpoint", "R", Menu.FILE, "Re-fetch"),
    ActionSpec("save_copy", "Save a copy as…", "", Menu.FILE),
    ActionSpec("open_config", "Preferences…", "comma", Menu.SETTINGS, "Config"),
    ActionSpec("help", "Keyboard shortcuts", "question_mark", Menu.HELP, "Help", True),
    ActionSpec("problems", "Problems", "exclamation_mark", Menu.CHECK, "Problems"),
    ActionSpec("create_ci_workflow", "Create CI workflow", "", Menu.CHECK),
    ActionSpec("clear_saved_graphs", "Clear saved graphs", "", Menu.SETTINGS),
    ActionSpec("lsp_setup", "Language server for .ttl files…", "", Menu.SETTINGS),
    # Ctrl+C / Cmd+C copy the selection or the focused value (quit stays on q / Ctrl+Q).
    ActionSpec("copy", "Copy", "ctrl+c,super+c", None, "Copy"),
    # Escape drops a mouse selection and its "copied" message. Priority so it wins while
    # text is selected; the app stands it aside otherwise.
    ActionSpec("clear_text_selection", "", "escape", None, priority=True),
    ActionSpec("quit", "Quit", "q", Menu.FILE, "Quit", True),
)


# Alt+letter opens a menu from anywhere (F10 then the bare letter does too). The id carries the
# title, so the one `action_menu(title)` method serves all six.
# Terminals send Option+F as ESC f, which Textual reads as ctrl+right (readline's "word forward"),
# so the File menu also answers to that.
_TERMINAL_ALIASES = {Menu.FILE: "ctrl+right"}


def _menu_keys(menu: Menu) -> str:
    return ",".join(filter(None, [f"alt+{menu.mnemonic}", _TERMINAL_ALIASES.get(menu)]))


ACTIONS = ACTIONS + tuple(
    ActionSpec(f"menu({menu.value!r})", f"{menu.value} menu", _menu_keys(menu)) for menu in Menu
)


def duplicate_keys(specs: tuple[ActionSpec, ...] = ACTIONS) -> list[str]:
    """The keys two specs both claim, sorted. Empty when every key means one thing."""
    seen: set[str] = set()
    twice: set[str] = set()
    for spec in specs:
        for key in filter(None, spec.keys.split(",")):  # an entry with no key claims none
            (twice if key in seen else seen).add(key)
    return sorted(twice)


_KEY_NAMES = {
    "slash": "/",
    "full_stop": ".",
    "comma": ",",
    "question_mark": "?",
    "exclamation_mark": "!",
}


def key_label(keys: str) -> str:
    """How the first of *keys* reads in a menu: ``full_stop`` is ``.``, ``f10`` is ``F10``."""
    first = keys.split(",")[0]
    if first in _KEY_NAMES:
        return _KEY_NAMES[first]
    return first.upper() if first.startswith("f") and first[1:].isdigit() else first


def menu_entries(menu: Menu, specs: tuple[ActionSpec, ...] = ACTIONS) -> list[ActionSpec]:
    """The specs that belong in *menu*, in the order the catalog lists them."""
    return [spec for spec in specs if spec.menu is menu]


FOOTER_LIMIT = 10  # the footer is a reminder of the main keys; the menu holds the rest


def footer_specs(specs: tuple[ActionSpec, ...] = ACTIONS) -> list[ActionSpec]:
    """The specs whose key the footer shows, in catalog order."""
    return [spec for spec in specs if spec.in_footer]


def shortcut_rows(
    specs: tuple[ActionSpec, ...] = ACTIONS,
) -> list[tuple[Menu, list[tuple[str, str]]]]:
    """For the help screen: per menu, the (key, label) of every entry that has a key."""
    rows = []
    for menu in Menu:
        entries = [
            (key_label(spec.keys), spec.label) for spec in menu_entries(menu, specs) if spec.keys
        ]
        if entries:
            rows.append((menu, entries))
    return rows


# Why an entry is greyed out, for the ones whose reason is not obvious. The menu shows it under
# the entry, so nobody has to guess what to turn on.
WHEN_UNAVAILABLE: dict[str, str] = {
    "open_agent": "Turn on the talk-to-graph plugin in Settings ▸ Plugins.",
    "open_editor": "Open a file first: the editor opens its folder.",
    "open_map": "This ster does not offer the map view.",
    "open_timeline": "This ster does not offer the timeline view.",
}
DEFAULT_UNAVAILABLE = "Not available right now."


def unavailable_reason(action: str) -> str:
    """The sentence under a greyed-out entry."""
    return WHEN_UNAVAILABLE.get(action, DEFAULT_UNAVAILABLE)


IN_MENU, IN_CONTEXT, IN_TUI, FOR_SCRIPTS = (
    "menu",
    "context",
    "tui",
    "cli",
)  # where a command-line command is in the app

# Where each command-line command is in the app. Every command has to be here, so adding one forces a
# decision: give it a menu entry, say it lives in the context menu, or say it is for scripts only.
# (kind, detail): kind "menu" -> detail is the action id; "context" and "tui" and "cli" -> detail is a note.

CLI_COMMANDS: dict[str, tuple[str, str]] = {
    "show": (IN_TUI, "opens this editor"),
    "add": (IN_CONTEXT, "Add subclass, Add narrower concept… in the Actions menu"),
    "remove": (IN_CONTEXT, "Delete… in the Actions menu"),
    "move": (IN_CONTEXT, "Move under a different parent… in the Actions menu"),
    "subclass": (IN_CONTEXT, "Add superclass… in the Actions menu"),
    "label": (IN_CONTEXT, "edit the label in the detail pane (Enter on the value)"),
    "define": (IN_CONTEXT, "edit the definition in the detail pane (Enter on the value)"),
    "relate": (IN_CONTEXT, "Add related… in the Actions menu"),
    "rename": (IN_CONTEXT, "Rename URI… in the Actions menu"),
    "handles": (FOR_SCRIPTS, "prints an index for scripts"),
    "validate": (FOR_SCRIPTS, "for scripts and CI: exit code 1 when it finds problems"),
    "lint": (FOR_SCRIPTS, "for scripts and CI: exit code 1 when a finding reaches --fail-on"),
    "convert": (IN_MENU, "save_copy"),
    "inspect": (FOR_SCRIPTS, "probes an endpoint before it is opened"),
    "init-ci": (IN_MENU, "create_ci_workflow"),
    "serve": (FOR_SCRIPTS, "a long-running server"),
    "desktop": (FOR_SCRIPTS, "starts the desktop window"),
    "cache": (IN_MENU, "clear_saved_graphs"),
    "viz": (FOR_SCRIPTS, "writes and checks viz tools"),
}
