"""The MCP face of a viz tool, and the address its links name."""

from __future__ import annotations

from types import SimpleNamespace

from ster import viz_offers
from ster.mcp_views import INLINE_HINT, HttpViewOpener
from ster.mcp_viz import SHOW_PREFIX, show, show_declaration, show_name
from ster.viz_tool import ViewDescriptor
from tests.support.fake_viz import FakeTool

SERVER = ("http://127.0.0.1", 8765)


def test_a_view_name_becomes_a_tool_name():
    assert show_name("road-map") == f"{SHOW_PREFIX}road_map"


def test_the_declaration_is_made_of_the_descriptor():
    descriptor = ViewDescriptor(
        name="road-map",
        kind="map",
        label="Road map",
        description="Draws places.",
        parameters={"type": "object", "properties": {"zoom": {"type": "integer"}}},
    )

    declared = show_declaration(descriptor)

    assert declared["name"] == "show_road_map"
    assert declared["description"] == "Road map. Draws places."
    assert declared["inputSchema"]["properties"]["zoom"] == {"type": "integer"}


def test_a_view_with_no_description_is_described_by_its_kind():
    declared = show_declaration(ViewDescriptor(name="t", kind="timeline", label="Time"))

    assert declared["description"] == "Time. Show a query's result as a timeline."


def test_a_link_names_the_address_the_caller_came_by_without_its_trailing_slash():
    assert viz_offers.server_address("https://ster.test/") == SERVER_URL


def test_a_link_names_the_configured_server_when_the_caller_did_not_come_over_http(monkeypatch):
    monkeypatch.setattr(viz_offers, "configured_server", lambda: SERVER)

    assert viz_offers.server_address(None) == "http://127.0.0.1:8765"
    assert viz_offers.server_address("") == "http://127.0.0.1:8765"


# ── a view of a result: opened on this machine, linked, or shown inline ────────

ROWS_RESULT = SimpleNamespace(columns=["x"], rows=[["a"], ["b"]], query_type="SELECT")
NO_ROWS_RESULT = SimpleNamespace(columns=["x"], rows=[], query_type="SELECT")
SERVER_URL = "https://ster.test"
PAGE = SERVER_URL + "/views/fake"
OPENED, HINT = "opened", "view_hint"


class Browser:
    """A browser opener that records what it was asked to open, and answers as told."""

    def __init__(self, opens: bool) -> None:
        self.opens = opens
        self.urls: list[str] = []

    def __call__(self, url: str) -> bool:
        self.urls.append(url)
        return self.opens


def _show(views, **args):
    return show(FakeTool(), ROWS_RESULT, {"query": "q", **args}, SERVER_URL, views)


def test_a_view_is_opened_on_the_callers_machine():
    browser = Browser(opens=True)

    out = _show(HttpViewOpener(open_browser=browser))

    assert browser.urls == [PAGE]
    assert out == {"view": "fake", "url": PAGE, "count": 2, OPENED: True}


def test_a_caller_that_asked_not_to_open_gets_the_link_and_nothing_is_opened():
    browser = Browser(opens=True)

    out = _show(HttpViewOpener(open_browser=browser), open=False)

    assert browser.urls == []
    assert out[OPENED] is False
    assert out["url"] == PAGE


def test_a_caller_with_no_way_to_open_a_browser_is_told_it_was_not_opened():
    out = _show(HttpViewOpener())

    assert out[OPENED] is False
    assert HINT not in out


def test_a_browser_that_would_not_open_is_reported_as_not_opened():
    browser = Browser(opens=False)

    out = _show(HttpViewOpener(open_browser=browser))

    assert browser.urls == [PAGE]
    assert out[OPENED] is False


def test_a_caller_that_draws_views_itself_is_told_how_when_nothing_was_opened():
    out = _show(HttpViewOpener(inline=True))

    assert out[OPENED] is False
    assert out[HINT] == INLINE_HINT


def test_a_view_that_was_opened_needs_no_hint_even_for_an_inline_caller():
    out = _show(HttpViewOpener(open_browser=Browser(opens=True), inline=True))

    assert out[OPENED] is True
    assert HINT not in out


def test_a_view_that_cannot_draw_the_result_says_why_and_opens_nothing():
    browser = Browser(opens=True)

    out = show(
        FakeTool(),
        NO_ROWS_RESULT,
        {"query": "q"},
        SERVER_URL,
        HttpViewOpener(open_browser=browser),
    )

    assert out == {"view": "fake", "unavailable": "no rows — run a query that returns some"}
    assert browser.urls == []
