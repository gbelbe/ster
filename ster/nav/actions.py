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
    ActionSpec("expand_all", "Expand all", "e", Menu.VIEW, "Expand all", True),
    ActionSpec("collapse_all", "Collapse all", "c", Menu.VIEW, "Collapse", True),
    ActionSpec("open_graph", "Graph", "g", Menu.EXPLORE, "GraphView", True),
    ActionSpec("open_query", "Query (SPARQL)", "s", Menu.EXPLORE, "SPARQL", True),
    ActionSpec("open_map", "Map", "m", Menu.EXPLORE, "Map", True),
    ActionSpec("open_timeline", "Timeline", "t", Menu.EXPLORE, "Timeline", True),
    ActionSpec("open_agent", "Ask the agent", "a", Menu.EXPLORE, "Agent", True),
    ActionSpec("cycle_theme", "Theme", "d", Menu.VIEW, "Theme"),
    ActionSpec("toggle_source", "Overview / Source", "r", Menu.VIEW, "Source", True),
    ActionSpec("open_files", "Open file…", "o", Menu.FILE, "Open file", True),
    ActionSpec("working_file", "Working file…", "f", Menu.FILE, "Working file", True),
    ActionSpec("refetch", "Re-fetch from endpoint", "R", Menu.FILE, "Re-fetch"),
    ActionSpec("open_config", "Preferences…", "comma", Menu.SETTINGS, "Config", True),
    ActionSpec("help", "Keyboard shortcuts", "question_mark", Menu.HELP, "Help", True),
    ActionSpec("problems", "Problems", "exclamation_mark", Menu.CHECK, "Problems"),
    # Ctrl+C / Cmd+C copy the selection or the focused value (quit stays on q / Ctrl+Q).
    ActionSpec("copy", "Copy", "ctrl+c,super+c", None, "Copy"),
    # Escape drops a mouse selection and its "copied" message. Priority so it wins while
    # text is selected; the app stands it aside otherwise.
    ActionSpec("clear_text_selection", "", "escape", None, priority=True),
    ActionSpec("quit", "Quit", "q", Menu.FILE, "Quit", True),
)


def duplicate_keys(specs: tuple[ActionSpec, ...] = ACTIONS) -> list[str]:
    """The keys two specs both claim, sorted. Empty when every key means one thing."""
    seen: set[str] = set()
    twice: set[str] = set()
    for spec in specs:
        for key in spec.keys.split(","):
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
