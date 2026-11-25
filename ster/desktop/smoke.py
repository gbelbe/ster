"""A window that looks instead of showing: proves a built app serves its page and its terminal UI, then closes."""

from __future__ import annotations

import importlib
import json
import urllib.request
from importlib.metadata import entry_points

TIMEOUT_SECONDS = 10
OK = 200
VIZ_TOOLS = "ster.viz_tools"
# What a built app loads only when a person asks for it, so a missing piece shows up here and not in front of them.
LOADED_ON_DEMAND = (
    "ster.tui.app",
    "ster.api",
    "ster.mcp_server",
    "ster.plugins.semanticdiff.history",
)
TURTLE = "<http://example.org/a> <http://example.org/b> <http://example.org/c> ."


class SmokeFailed(RuntimeError):
    """The app did not serve what a window would show."""


def _read(url: str) -> tuple[int, bytes]:
    with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as answer:  # noqa: S310  # NOSONAR - the loopback address the launcher just served
        return answer.status, answer.read()


def installation_problems() -> list[str]:
    """What this installation cannot load: the views ster discovers by name, the screens and servers it imports late."""
    problems = []
    tools = entry_points(group=VIZ_TOOLS)
    if not tools:
        problems.append(f"no view is registered under {VIZ_TOOLS}")
    for tool in tools:
        problems += _load_problem(f"view {tool.name}", tool.load)
    for name in LOADED_ON_DEMAND:
        problems += _load_problem(name, lambda name=name: importlib.import_module(name))
    problems += _load_problem("reading a Turtle file", _read_turtle)
    return problems


def _load_problem(what: str, load) -> list[str]:  # type: ignore[no-untyped-def]
    try:
        load()
    except Exception as error:  # noqa: BLE001  # any failure to load is the finding
        return [f"{what}: {type(error).__name__}: {error}"]
    return []


def _read_turtle() -> None:
    from rdflib import Graph  # noqa: PLC0415

    Graph().parse(data=TURTLE, format="turtle")


class SmokeWindow:
    """Fetches the page's tab list and the first tab, and says what it saw; raises when something is missing."""

    def __init__(self, say) -> None:
        self._say = say

    def show(self, url: str, title: str) -> None:
        problems = installation_problems()
        if problems:
            raise SmokeFailed("this installation cannot load: " + "; ".join(problems))
        status, page = _read(url)
        if status != OK or not page:
            raise SmokeFailed(f"the page at {url} answered {status}")
        status, listing = _read(url + "tabs")
        tabs = json.loads(listing)["tabs"]
        if status != OK or [tab["label"] for tab in tabs] != [title]:
            raise SmokeFailed(f"the page lists {tabs}, not one tab named {title}")
        status, terminal = _read(tabs[0]["url"])
        if status != OK or not terminal:
            raise SmokeFailed(f"the terminal UI at {tabs[0]['url']} answered {status}")
        self._say(f"smoke ok: {title} serves its page and its terminal UI")
