"""The MCP face of a viz tool, and the address its links name."""

from __future__ import annotations

from ster import viz_offers
from ster.mcp_viz import SHOW_PREFIX, show_declaration, show_name
from ster.viz_tool import ViewDescriptor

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
    assert viz_offers.server_address("https://ster.test/") == "https://ster.test"


def test_a_link_names_the_configured_server_when_the_caller_did_not_come_over_http(monkeypatch):
    monkeypatch.setattr(viz_offers, "configured_server", lambda: SERVER)

    assert viz_offers.server_address(None) == "http://127.0.0.1:8765"
    assert viz_offers.server_address("") == "http://127.0.0.1:8765"
