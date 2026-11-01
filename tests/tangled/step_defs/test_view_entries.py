"""BDD step definitions for tests/features/tui/view_entries.feature."""

from __future__ import annotations

import pytest
from pytest_bdd import given, parsers, scenarios, then

from ster.tui import view_actions
from ster.tui import view_catalog as front_end
from ster.view_catalog import ApiViews
from ster.viewer_server import ApiServerViewer

scenarios("../../features/tui/view_entries.feature")

EDITOR_KEYS = ("open_map", "open_timeline")
WORKSPACE_KEYS = ("map", "timeline", "graph")


@pytest.fixture
def ctx() -> dict:
    return {}


@given("no view catalog is installed")  # noqa: V103  # pytest-bdd step, collected by decorator
def given_none() -> None:
    front_end.install(None)


@given("the real view catalog is installed")  # noqa: V103  # pytest-bdd step, collected by decorator
def given_real() -> None:
    front_end.install(ApiViews(ApiServerViewer()))


@then("the editor offers no map key, no timeline key and no graph key")  # noqa: V103  # pytest-bdd step, collected by decorator
def then_editor_none() -> None:
    assert [view_actions.is_offered(key) for key in (*EDITOR_KEYS, "graph")] == [False] * 3


@then("the query workspace offers no map key, no timeline key and no graph key")  # noqa: V103  # pytest-bdd step, collected by decorator
def then_workspace_none() -> None:
    assert [view_actions.is_offered(key) for key in WORKSPACE_KEYS] == [False] * 3


@then("the editor offers the map key and the timeline key")  # noqa: V103  # pytest-bdd step, collected by decorator
def then_editor_all() -> None:
    assert [view_actions.is_offered(key) for key in EDITOR_KEYS] == [True, True]


@then("the query workspace offers the map key, the timeline key and the graph key")  # noqa: V103  # pytest-bdd step, collected by decorator
def then_workspace_all() -> None:
    assert [view_actions.is_offered(key) for key in WORKSPACE_KEYS] == [True] * 3


@then(parsers.parse('the key "{key}" is left to the screen'))  # noqa: V103  # pytest-bdd step, collected by decorator
def then_untouched(key: str) -> None:
    assert view_actions.is_offered(key) is None
