"""The editor and the query workspace ask the catalog before they claim a view key."""

from __future__ import annotations

import pytest

from ster.model import Taxonomy
from ster.tui import view_catalog as front_end
from ster.tui.app import OntologyApp
from ster.tui.query_screen import QueryScreen
from ster.view_catalog import ApiViews
from ster.viewer_server import ApiServerViewer

pytestmark = pytest.mark.tui  # noqa: V107  # pytest reads it

NO_PARAMETERS: tuple[object, ...] = ()
EDITOR_VIEW_KEYS = ["open_map", "open_timeline"]
WORKSPACE_VIEW_KEYS = ["map", "timeline", "graph"]


def _app() -> OntologyApp:
    return OntologyApp(Taxonomy(), source="demo.ttl")


@pytest.mark.parametrize("key", EDITOR_VIEW_KEYS)
def test_the_editor_stands_a_view_key_aside_when_no_view_is_installed(key) -> None:
    front_end.install(None)

    assert _app().check_action(key, NO_PARAMETERS) is False


@pytest.mark.parametrize("key", EDITOR_VIEW_KEYS)
def test_the_editor_keeps_a_view_key_when_the_catalog_offers_the_view(key) -> None:
    front_end.install(ApiViews(ApiServerViewer()))

    assert _app().check_action(key, NO_PARAMETERS) is True


@pytest.mark.parametrize("key", WORKSPACE_VIEW_KEYS)
def test_the_query_workspace_stands_a_view_key_aside_when_no_view_is_installed(key) -> None:
    front_end.install(None)

    assert QueryScreen(Taxonomy()).check_action(key, NO_PARAMETERS) is False


@pytest.mark.parametrize("key", WORKSPACE_VIEW_KEYS)
def test_the_query_workspace_keeps_a_view_key_when_the_catalog_offers_the_view(key) -> None:
    front_end.install(ApiViews(ApiServerViewer()))

    assert QueryScreen(Taxonomy()).check_action(key, NO_PARAMETERS) is True


def test_a_key_that_opens_no_view_is_left_to_textual() -> None:
    front_end.install(None)

    assert QueryScreen(Taxonomy()).check_action("run", NO_PARAMETERS) is True
