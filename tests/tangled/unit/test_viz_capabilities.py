"""viz.enabled / viz.default, the entry-point discovery, and GET /api/capabilities."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from ster import server_settings
from ster.api import SSEBroadcaster, create_app
from ster.viz_discovery import build_registry, installed_tools
from ster.viz_registry import VizRegistry, VizRegistryError
from tests.support.fake_viz import FakeTool
from tests.support.places_and_dates import load_places_and_dates

TOKEN = "test-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
ROUTE = "/api/capabilities"
MAP, GRAPH = "map", "graph"
DEFAULT, ENABLED, TOOLS = "default", "enabled", "viz_tools"
SHIPPED = [
    "charts",
    "graph",
    "map",
    "timeline",
]  # the viz tools ster installs itself, by entry point


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    path = tmp_path / "server_config.json"
    monkeypatch.setattr(server_settings, "_SERVER_CONFIG_FILE", path)
    return path


def entry_point(tmp_path, monkeypatch, name, target):
    """Install a fake package declaring *name* = *target* in the group ster.viz_tools."""
    import importlib  # noqa: PLC0415

    info = tmp_path / f"fake_{name}-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: fake-{name}\nVersion: 1.0\n")
    (info / "entry_points.txt").write_text(f"[ster.viz_tools]\n{name} = {target}\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    importlib.invalidate_caches()


def client(tmp_path, registry=None) -> TestClient:
    app = create_app(
        load_places_and_dates(tmp_path),
        TOKEN,
        SSEBroadcaster(),
        lambda _t: None,
        viz_registry=registry,
    )
    return TestClient(app)


# ── the settings ────────────────────────────────────────────────────────────────


def test_without_a_setting_every_tool_is_enabled_and_none_is_chosen(cfg):
    assert server_settings.load_viz_config() == (None, {})


def test_the_enabled_list_and_the_default_per_kind_are_read(cfg):
    cfg.write_text(json.dumps({"viz": {ENABLED: [MAP, "x"], DEFAULT: {MAP: "x"}}}))
    assert server_settings.load_viz_config() == ([MAP, "x"], {MAP: "x"})


def test_an_empty_enabled_list_means_none_not_all(cfg):
    cfg.write_text(json.dumps({"viz": {ENABLED: []}}))
    assert server_settings.load_viz_config()[0] == []


@pytest.mark.parametrize("viz", ["text", 3, {ENABLED: "map"}, {DEFAULT: ["map"]}, None])
def test_a_setting_of_the_wrong_shape_is_ignored(cfg, viz):
    cfg.write_text(json.dumps({"viz": viz}))
    assert server_settings.load_viz_config() == (None, {})


def test_viz_settings_sit_beside_the_other_sections(cfg):
    cfg.write_text(json.dumps({"port": 1234, "viz": {ENABLED: [MAP]}}))
    server_settings.save_server_config("http://127.0.0.1", 4321)
    assert server_settings.load_viz_config()[0] == [MAP]


# ── discovery and the registry of this server ───────────────────────────────────


def test_the_tool_ster_ships_is_installed_by_default():
    assert sorted(t.descriptor.name for t in installed_tools()) == SHIPPED


def test_an_installed_tool_is_loaded_from_its_entry_point(tmp_path, monkeypatch):
    entry_point(tmp_path, monkeypatch, "fake", "tests.support.fake_viz:FakeTool")
    assert sorted(t.descriptor.name for t in installed_tools()) == sorted([*SHIPPED, "fake"])


def test_a_tool_that_fails_to_load_is_named_in_the_error(tmp_path, monkeypatch):
    entry_point(tmp_path, monkeypatch, "broken", "no_such_module_anywhere:Tool")
    with pytest.raises(VizRegistryError, match=r"'broken' failed to load: ModuleNotFoundError"):
        installed_tools()


def test_the_registry_applies_the_settings_to_what_is_given(cfg):
    cfg.write_text(json.dumps({"viz": {ENABLED: [MAP]}}))
    registry = build_registry([FakeTool(MAP, MAP), FakeTool(GRAPH, GRAPH)])
    assert [t.descriptor.name for t in registry.tools] == [MAP]


def test_a_setting_naming_a_tool_that_is_not_installed_stops_the_start(cfg):
    cfg.write_text(json.dumps({"viz": {ENABLED: ["ghost"]}}))
    with pytest.raises(VizRegistryError, match="ghost"):
        build_registry([])


# ── the route ───────────────────────────────────────────────────────────────────


def test_capabilities_need_the_token(tmp_path):
    assert client(tmp_path).get(ROUTE).status_code == 401  # noqa: PLR2004


def test_a_server_with_no_tool_lists_none(tmp_path):
    body = client(tmp_path).get(ROUTE, headers=AUTH).json()
    assert body == {"viz_contract_version": 1, TOOLS: []}


def test_the_enabled_tools_are_listed_with_their_descriptors(tmp_path):
    registry = VizRegistry([FakeTool(MAP, MAP), FakeTool(GRAPH, GRAPH)], enabled=[MAP])
    body = client(tmp_path, registry).get(ROUTE, headers=AUTH).json()
    assert [t["name"] for t in body[TOOLS]] == [MAP]
    assert body[TOOLS][0]["parameters"] == {"type": "object"}
    assert body[TOOLS][0][DEFAULT] is True
