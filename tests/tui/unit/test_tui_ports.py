"""One call fills every slot the TUI reads from, and one call empties them."""

from __future__ import annotations

import pytest

from ster.tui import (
    agent,
    file_activity,
    graphs,
    lint,
    ports,
    repository,
    sparql,
    view_catalog,
    viewer_server,
)

SLOTS = {
    "repository": repository,
    "graphs": graphs,
    "view_catalog": view_catalog,
    "viewer_server": viewer_server,
    "file_activity": file_activity,
    "lint": lint,
    "agent": agent,
    "sparql": sparql,
}


def _everything() -> ports.Ports:
    return ports.Ports(**{name: object() for name in SLOTS})  # type: ignore[arg-type]


@pytest.fixture
def held():
    """The ports a test installs; every slot is emptied again afterwards."""
    ports.install(None)
    yield _everything()
    ports.install(None)


@pytest.mark.parametrize("name", sorted(SLOTS))
def test_installing_ports_fills_each_slot_with_its_own_adapter(held, name: str) -> None:
    ports.install(held)

    assert SLOTS[name].current() is getattr(held, name)


@pytest.mark.parametrize("name", sorted(SLOTS))
def test_installing_none_empties_each_slot(held, name: str) -> None:
    ports.install(held)

    ports.install(None)

    assert SLOTS[name].current() is not getattr(held, name)
