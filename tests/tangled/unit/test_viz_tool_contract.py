"""ster.viz_tool: the descriptor, the offer and the host a tool is written against."""

from __future__ import annotations

import pytest

from ster.result_profile import profile_of
from ster.viz_tool import CONTRACT_VERSION, ViewDescriptor, ViewOffer, ViewRequest, VizTool
from tests.support.fake_viz import FakeTool, RecordingHost

REQUEST = ViewRequest(sparql="SELECT 1", base_url="https://ster.example.org")


@pytest.mark.parametrize("name", ["map", "map-next", "chart2", "a"])
def test_a_view_name_is_lower_case_words_joined_by_dashes(name):
    assert ViewDescriptor(name=name, kind="map", label="Map").name == name


@pytest.mark.parametrize("name", ["", "Map", "map next", "2map", "map_x", "-map", "map/x"])
def test_a_bad_view_name_is_refused(name):
    with pytest.raises(ValueError, match="view name"):
        ViewDescriptor(name=name, kind="map", label="Map")


def test_a_bad_view_kind_is_refused():
    with pytest.raises(ValueError, match="view kind"):
        ViewDescriptor(name="map", kind="Map!", label="Map")


@pytest.mark.parametrize("label", ["", "   "])
def test_a_view_needs_a_label(label):
    with pytest.raises(ValueError, match="needs a label"):
        ViewDescriptor(name="map", kind="map", label=label)


def test_a_descriptor_targets_the_current_contract_by_default():
    assert ViewDescriptor(name="map", kind="map", label="Map").contract_version == CONTRACT_VERSION


def test_an_offer_is_a_link_or_a_reason():
    link = ViewOffer.link("https://x/y", 3)
    refusal = ViewOffer.refusal("nothing to draw")
    assert (link.url, link.reason, link.count) == ("https://x/y", None, 3)
    assert (refusal.url, refusal.reason, refusal.count) == (None, "nothing to draw", 0)


def test_an_offer_with_both_or_neither_is_refused():
    with pytest.raises(ValueError, match="never both"):
        ViewOffer(url="https://x", reason="why")
    with pytest.raises(ValueError, match="never neither"):
        ViewOffer()


def test_a_tool_is_recognised_by_its_shape():
    assert isinstance(FakeTool(), VizTool)
    assert not isinstance(object(), VizTool)


def test_a_tool_offers_a_link_built_from_the_public_base_url():
    offer = FakeTool().offer(profile_of(["x"], [["a"], ["b"]]), REQUEST)
    assert offer == ViewOffer.link("https://ster.example.org/views/fake", 2)


def test_a_tool_refuses_with_a_reason_that_says_what_to_do():
    offer = FakeTool().offer(profile_of(["x"], []), REQUEST)
    assert offer.url is None
    assert "run a query" in (offer.reason or "")


def test_a_tool_mounts_its_pages_and_assets_on_the_host():
    host, tool = RecordingHost(), FakeTool("demo")
    tool.mount(host)
    assert list(host.pages) == ["/"]
    assert host.render("/", embed=True) == "<p>demo True</p>"
    assert len(host.asset_dirs) == 1
