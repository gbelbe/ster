"""Where the ster server's settings live: its address, the graph-viewer thresholds and the API token.

Plain file IO under ``~/.config/ster``. It knows nothing about the running server (no uvicorn, no
watcher), so a front-end that only needs to read or edit a setting does not import the server.
:mod:`ster.api_server` re-exports the public names, so existing imports keep working.
"""

from __future__ import annotations

import json
import os
import secrets
from pathlib import Path
from typing import Final

from . import paths

_TOKEN_FILE = paths.config_dir() / "api_token"
_SERVER_CONFIG_FILE = paths.config_dir() / "server_config.json"

# A program that starts ster as a part of itself (the desktop app) names the address its server must use, so it never
# shares one with another ster on the machine. The environment wins over the saved settings.
SERVER_URL_ENV = "STER_SERVER_URL"
SERVER_PORT_ENV = "STER_SERVER_PORT"

_DEFAULT_SERVER_URL = "http://127.0.0.1"  # NOSONAR - local-only address, not a network destination
_DEFAULT_SERVER_PORT = 8765
MAX_PORT = 65536  # one past the highest port number


# How much of a graph the viewer draws before it starts holding things back.
# Every one is a count of nodes, and every one is editable in `ster setup` →
# Graph Viz, because the right number depends on the ontology and on the machine
# looking at it — a 200-class vocabulary on a laptop is not a 20,000-individual
# dataset on a workstation.
GRAPH_VIZ_DEFAULTS: Final[dict[str, int]] = {
    # Above this many classes (or concepts), the first view shows roots only.
    "classCollapse": 150,
    # Above this many individuals, they are replaced by a count on their class.
    "individualCollapse": 150,
    # Most individuals one class hands back when expanded.
    "classExpand": 200,
    # Above this many nodes, edge labels and arrowheads stop being drawn.
    "lodEdges": 300,
    # Above this many nodes, node labels stop being drawn and nodes shrink.
    "lodNodes": 800,
}


def _read_config() -> dict:
    """The whole config file, or an empty dict when absent or unreadable."""
    if not _SERVER_CONFIG_FILE.exists():
        return {}
    try:
        data = json.loads(_SERVER_CONFIG_FILE.read_text())
    except Exception:  # noqa: BLE001 - an unreadable config falls back to defaults
        return {}
    return data if isinstance(data, dict) else {}


def _merge_config(**changes: object) -> None:
    """Write *changes* into the config file, leaving every other key alone.

    The file holds more than one section now, so a section that writes it whole
    silently erases the others — which is exactly what the previous
    ``save_server_config`` did.
    """
    data = _read_config()
    data.update(changes)
    _SERVER_CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    _SERVER_CONFIG_FILE.write_text(json.dumps(data, indent=2))


def configured_server() -> tuple[str, int]:
    """The (url, port) wanted: the environment's, else the saved config's, else the defaults."""
    data = _read_config()
    try:
        url = str(data.get("url", _DEFAULT_SERVER_URL))
        port = int(data.get("port", _DEFAULT_SERVER_PORT))
    except (TypeError, ValueError):  # a hand-edited port that is not a number
        url, port = _DEFAULT_SERVER_URL, _DEFAULT_SERVER_PORT
    return os.environ.get(SERVER_URL_ENV) or url, _port_from_environment() or port


def _port_from_environment() -> int | None:
    """The port the environment asks for, or None when it names none or is not a port number."""
    text = os.environ.get(SERVER_PORT_ENV, "")
    return int(text) if text.isdigit() and 0 < int(text) < MAX_PORT else None


def save_server_config(url: str, port: int) -> None:
    """Persist server url and port, leaving the other config sections intact."""
    _merge_config(url=url, port=port)


def load_graph_viz_config() -> dict[str, int]:
    """The graph-viewer thresholds, each falling back to its own default.

    Per key rather than all-or-nothing: a config written by an older ster, or
    hand-edited to set one value, still gets defaults for everything it omits.
    A value that is not a positive integer is ignored in favour of the default —
    a threshold of 0 or -1 would mean "always collapse", which no one wants and
    which reads as a typo.
    """
    stored = _read_config().get("graphViz")
    stored = stored if isinstance(stored, dict) else {}
    out: dict[str, int] = {}
    for key, fallback in GRAPH_VIZ_DEFAULTS.items():
        try:
            value = int(stored[key])
        except (KeyError, TypeError, ValueError):
            value = fallback
        out[key] = value if value > 0 else fallback
    return out


def save_graph_viz_config(values: dict[str, int]) -> None:
    """Persist the graph-viewer thresholds, leaving url/port intact."""
    _merge_config(graphViz={k: int(values[k]) for k in GRAPH_VIZ_DEFAULTS if k in values})


def load_viz_config() -> tuple[list[str] | None, dict[str, str]]:
    """``(viz.enabled, viz.default)``: the viz tools turned on, and the one chosen per kind.

    ``enabled`` is ``None`` when the setting is absent, which means every installed tool; an
    explicit list (even an empty one) turns on exactly those. A value of the wrong shape is
    ignored, like the graph-viewer thresholds, rather than stopping the server from starting.
    """
    stored = _read_config().get("viz")
    stored = stored if isinstance(stored, dict) else {}
    enabled = stored.get("enabled")
    chosen = stored.get("default")
    return (
        [str(name) for name in enabled] if isinstance(enabled, list) else None,
        {str(kind): str(name) for kind, name in chosen.items()} if isinstance(chosen, dict) else {},
    )


def _load_or_create_token() -> str:
    if _TOKEN_FILE.exists():
        return _TOKEN_FILE.read_text().strip()
    token = secrets.token_urlsafe(32)
    _TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    _TOKEN_FILE.write_text(token)
    return token


def load_token() -> str:
    """Return the persisted API bearer token (creating one if absent)."""
    return _load_or_create_token()


def save_token(token: str) -> None:
    """Persist the API bearer token."""
    _TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    _TOKEN_FILE.write_text(token.strip())


def token_file() -> Path:
    """Where the API bearer token is persisted."""
    return _TOKEN_FILE
