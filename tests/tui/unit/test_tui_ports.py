"""One call fills every slot the TUI reads from, and one call empties them."""

from __future__ import annotations

import pytest

from ster.tui import (
    agent,
    file_activity,
    graphs,
    lint,
    plugin_screens,
    ports,
    project_tools,
    repository,
    sparql,
    view_catalog,
    viewer_server,
)

# For each field of Ports: how to read what the TUI would use now.
CURRENT = {
    "repository": repository.current,
    "graphs": graphs.current,
    "view_catalog": view_catalog.current,
    "viewer_server": viewer_server.current,
    "file_activity": file_activity.current,
    "lint": lint.current,
    "agent": agent.current,
    "sparql": sparql.current,
    "lint_screens": plugin_screens.lint,
    "trace_screens": plugin_screens.trace,
    "project_tools": project_tools.current,
}


def _everything() -> ports.Ports:
    return ports.Ports(**{name: object() for name in CURRENT})  # type: ignore[arg-type]


@pytest.fixture
def held():
    """The ports a test installs; every slot is emptied again afterwards."""
    ports.install(None)
    yield _everything()
    ports.install(None)


@pytest.mark.parametrize("name", sorted(CURRENT))
def test_installing_ports_fills_each_slot_with_its_own_adapter(held, name: str) -> None:
    ports.install(held)

    assert CURRENT[name]() is getattr(held, name)


@pytest.mark.parametrize("name", sorted(CURRENT))
def test_installing_none_empties_each_slot(held, name: str) -> None:
    ports.install(held)

    ports.install(None)

    assert CURRENT[name]() is not getattr(held, name)
