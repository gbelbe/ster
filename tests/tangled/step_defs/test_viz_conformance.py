"""BDD step definitions for the conformance suite scenarios."""

from __future__ import annotations

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster.viz_kit.testing import VizToolConformance
from tests.support import broken_viz as broken
from tests.support.fake_viz import EscapingTool
from tests.support.viz_conformance import CHECKS

scenarios("../../features/viz/conformance_suite.feature")

TOOL, FAILURES = "tool", "failures"


@pytest.fixture
def ctx():
    return {}


@given("a well-formed viz tool")  # noqa: V103
def given_good(ctx):
    ctx[TOOL] = EscapingTool


@given("a viz tool that builds its links on localhost")  # noqa: V103
def given_localhost(ctx):
    ctx[TOOL] = broken.IgnoresBaseUrl


@given("a viz tool whose assets load a script from a CDN")  # noqa: V103
def given_cdn(ctx):
    ctx[TOOL] = broken.LoadsFromCdn


@when("the conformance suite runs against it")  # noqa: V103
def when_run(ctx):
    class Suite(VizToolConformance):
        tool = "fake"

        def make_tool(self):
            return ctx[TOOL]()

    failures = {}
    for check in CHECKS:
        try:
            getattr(Suite(), check)()
        except AssertionError as caught:
            failures[check.removeprefix("test_")] = str(caught)
    ctx[FAILURES] = failures


@then(parsers.parse("all {count:d} checks pass"))  # noqa: V103
def then_all_pass(ctx, count):
    assert len(CHECKS) == count
    assert ctx[FAILURES] == {}


@then(parsers.parse('the check "{name}" fails saying that {reason}'))  # noqa: V103
def then_fails(ctx, name, reason):
    expected = {
        "the public base URL is ignored": "public base URL",
        "an external address is loaded": "external address",
    }[reason]
    assert expected in ctx[FAILURES][name]


@then(parsers.parse("the other {count:d} checks pass"))  # noqa: V103
def then_others_pass(ctx, count):
    assert len(CHECKS) - len(ctx[FAILURES]) == count
