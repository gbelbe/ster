"""ster.viz_registry: installed, enabled, default, and the refusals that name the cause."""

from __future__ import annotations

import pytest

from ster.result_profile import profile_of
from ster.viz_registry import VizRegistry, VizRegistryError
from ster.viz_tool import ViewRequest
from tests.support.fake_viz import FakeTool

REQUEST = ViewRequest(sparql="SELECT 1", base_url="https://ster.example.org")


GRAPH = "graph"


def names(registry):
    return [t.descriptor.name for t in registry.tools]


def test_every_installed_tool_is_enabled_when_no_setting_says_otherwise():
    registry = VizRegistry([FakeTool("a", "map"), FakeTool("b", GRAPH)])
    assert names(registry) == ["a", "b"]


def test_an_installed_tool_that_is_not_enabled_is_left_out():
    registry = VizRegistry([FakeTool("a", "map"), FakeTool("b", GRAPH)], enabled=["a"])
    assert names(registry) == ["a"]
    assert [c["name"] for c in registry.capabilities()] == ["a"]
    assert registry.get("b") is None


def test_no_tool_is_enabled_by_an_empty_list():
    assert VizRegistry([FakeTool()], enabled=[]).tools == ()


def test_an_enabled_tool_that_is_not_installed_is_an_error_naming_both_lists():
    with pytest.raises(VizRegistryError, match=r"'ghost'.*not installed.*installed: a, b"):
        VizRegistry([FakeTool("b", "x"), FakeTool("a", "y")], enabled=["a", "ghost"])


def test_nothing_installed_is_said_so():
    with pytest.raises(VizRegistryError, match="installed: none"):
        VizRegistry([], enabled=["ghost"])


def test_the_enabled_order_is_kept_and_repeats_are_dropped():
    registry = VizRegistry([FakeTool("a", "x"), FakeTool("b", "y")], enabled=["b", "a", "b"])
    assert names(registry) == ["b", "a"]


def test_two_tools_with_one_name_are_refused():
    with pytest.raises(VizRegistryError, match="both named 'a'"):
        VizRegistry([FakeTool("a", "x"), FakeTool("a", "y")])


def test_a_tool_of_another_contract_version_is_refused_with_both_versions():
    with pytest.raises(VizRegistryError, match=r"'old'.*version 0.*supports 1"):
        VizRegistry([FakeTool("old", version=0)])


def test_an_unsupported_tool_that_is_not_enabled_is_still_refused():
    with pytest.raises(VizRegistryError, match="version"):
        VizRegistry([FakeTool("a", "x"), FakeTool("old", "y", version=2)], enabled=["a"])


def test_two_tools_of_one_kind_need_a_default():
    with pytest.raises(
        VizRegistryError, match=r"'a' and 'b' are both enabled map tools.*viz.default.map"
    ):
        VizRegistry([FakeTool("a", "map"), FakeTool("b", "map")])


def test_two_tools_of_one_kind_work_when_one_is_chosen():
    registry = VizRegistry([FakeTool("a", "map"), FakeTool("b", "map")], defaults={"map": "b"})
    assert registry.default_for("map").descriptor.name == "b"
    assert [(c["name"], c["default"]) for c in registry.capabilities()] == [
        ("a", False),
        ("b", True),
    ]


def test_only_one_enabled_of_a_kind_needs_no_default():
    registry = VizRegistry([FakeTool("a", "map"), FakeTool("b", "map")], enabled=["a"])
    assert registry.default_for("map").descriptor.name == "a"


def test_a_default_must_be_an_enabled_tool_of_that_kind():
    with pytest.raises(VizRegistryError, match=r"viz.default.map is 'c'"):
        VizRegistry([FakeTool("a", "map"), FakeTool("c", GRAPH)], defaults={"map": "c"})


def test_a_kind_with_no_tool_has_no_default():
    assert VizRegistry([FakeTool("a", "map")]).default_for(GRAPH) is None


def test_capabilities_are_plain_data_per_tool():
    (capability,) = VizRegistry([FakeTool("a", "map")]).capabilities()
    assert capability == {
        "name": "a",
        "kind": "map",
        "label": "A",
        "description": "",
        "parameters": {"type": "object"},
        "default": True,
    }


def test_offers_ask_every_enabled_tool_and_only_those():
    registry = VizRegistry([FakeTool("a", "x"), FakeTool("b", "y")], enabled=["a"])
    offers = registry.offers(profile_of(["c"], [["v"]]), REQUEST)
    assert list(offers) == ["a"]
    assert offers["a"].count == 1
