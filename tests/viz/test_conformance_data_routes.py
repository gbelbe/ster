"""The conformance suite looks at a tool's data routes as it looks at its pages."""

from __future__ import annotations

import pytest

from ster.viz_kit.testing import VizToolConformance
from tests.support.fake_viz import FakeTool

ITEMS = "/items"


class _OnlyData(FakeTool):
    """Mounts a data route and nothing else."""

    def mount(self, host) -> None:
        host.api(ITEMS, lambda request, data: {})


class _TwiceTheSameRoute(_OnlyData):
    def mount(self, host) -> None:
        host.api(ITEMS, lambda request, data: {})
        host.api(ITEMS, lambda request, data: {})


class _BadRoute(_OnlyData):
    def mount(self, host) -> None:
        host.api("/../secrets", lambda request, data: {})


def _suite(tool_class):
    class Suite(VizToolConformance):
        def make_tool(self):
            return tool_class()

    return Suite()


def test_a_tool_that_only_serves_data_has_mounted_something() -> None:
    _suite(_OnlyData).test_mount()


def test_a_data_route_declared_twice_is_named() -> None:
    with pytest.raises(AssertionError, match=r"routes declared twice: \['api /items'\]"):
        _suite(_TwiceTheSameRoute).test_mount()


def test_a_data_route_that_climbs_out_of_the_prefix_is_refused() -> None:
    with pytest.raises(AssertionError, match=r"bad route '/../secrets'"):
        _suite(_BadRoute).test_mount()
