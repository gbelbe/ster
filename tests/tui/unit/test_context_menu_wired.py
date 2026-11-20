"""Every entry of a context menu has something that runs it.

The context menu is the list of what can be done to the selected item. An entry added
there with no handler behind it would answer "This action isn't wired up yet" when chosen;
this test makes that a failure of the build instead.
"""

from __future__ import annotations

import pytest

from ster import store
from ster.tui import edits
from ster.tui.app import OntologyApp

from .test_tui_data import DEMO

# Handled by name in the app, ahead of the tables (see _ContextMenuMixin / _RowActionsMixin).
HANDLED_BY_NAME = {
    "rename",
    "edit_property",
    "view_ontology_graph",
    "view_focused_graph",
    "view_lint",
}

KINDS = sorted(edits._CONTEXT_ACTIONS)


@pytest.fixture(scope="module")
def app() -> OntologyApp:
    return OntologyApp(store.load(DEMO), source="demo.ttl")


def _handled(app: OntologyApp, action: str) -> bool:
    return (
        action in HANDLED_BY_NAME
        or action in app._ENTITY_ACTION_HANDLERS
        or app._route_action(action) is not None
        or action in edits._DIRECT_REGISTRY
    )


@pytest.mark.parametrize("kind", KINDS)
def test_every_context_menu_entry_has_a_handler(app: OntologyApp, kind: str) -> None:
    unhandled = [
        action for _label, action in edits.context_actions(kind) if not _handled(app, action)
    ]

    assert unhandled == []


@pytest.mark.parametrize("kind", KINDS)
def test_a_context_menu_offers_each_action_once(kind: str) -> None:
    actions = [action for _label, action in edits.context_actions(kind)]

    assert len(actions) == len(set(actions))


def test_an_action_nothing_handles_is_reported(app: OntologyApp) -> None:
    assert not _handled(app, "no_such_action")
