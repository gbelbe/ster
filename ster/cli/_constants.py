"""Sentinel paths, ANSI menu colours, and other CLI-wide constants."""

from __future__ import annotations

from pathlib import Path

from . import _app

# Sentinels returned by _pick_file_interactive for special menu entries
_GRAPH_SENTINEL: Path = Path(".__ster_graph__")
_CHANGE_FILE_SENTINEL: Path = Path(".__ster_change_file__")  # home menu → reselect the file
_DEMO_SENTINEL: Path = Path(".__ster_demo__")  # home menu → load the bundled sample
_FOLDER_SENTINEL: Path = Path(".__ster_folder__")  # file list → open the whole folder
_ENDPOINT_SENTINEL: Path = Path(".__ster_endpoint__")  # file list → open a SPARQL endpoint
_MCP_SENTINEL: Path = Path(".__ster_mcp__")  # home menu → start MCP + copy endpoint
_AGENT_SENTINEL: Path = Path(".__ster_agent__")  # home menu → the talk-to-graph page
_HISTORY_SENTINEL: Path = Path(".__ster_history__")  # home menu → semantic history
_QUIT_SENTINEL: Path = Path(".__ster_quit__")
_PICKER_RETRY: Path = Path(
    ".__ster_picker_retry__"
)  # _pick_file_interactive: invalid input, loop again

# The bundled mixed SKOS+OWL sample, shipped inside the package (ster/tui/).
_DEMO_FILE: Path = Path(__file__).parent.parent / "tui" / "mixed-gear-demo.ttl"

# Home action-menu row colours (ANSI), keyed by sentinel; ``True`` = the "open" action.
_MENU_COLOURS: dict[object, str] = {
    True: _app._ANSI_BRIGHT_CYAN,  # bright cyan — TTL Viewer-Editor (the primary action)
    _GRAPH_SENTINEL: _app._ANSI_YELLOW,
    _FOLDER_SENTINEL: _app._ANSI_BRIGHT_CYAN,
    _DEMO_SENTINEL: _app._ANSI_GREEN,
    _ENDPOINT_SENTINEL: _app._ANSI_GREEN,
    _MCP_SENTINEL: _app._ANSI_MAGENTA,
    _AGENT_SENTINEL: _app._ANSI_MAGENTA,
    _HISTORY_SENTINEL: _app._ANSI_YELLOW,
    _CHANGE_FILE_SENTINEL: _app._ANSI_CYAN,
    _QUIT_SENTINEL: _app._ANSI_RED,
}
