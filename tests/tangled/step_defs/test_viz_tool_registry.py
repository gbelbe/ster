"""BDD step definitions for the viz tool registry scenarios."""

from __future__ import annotations

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster.viz_registry import VizRegistry, VizRegistryError
from tests.support.fake_viz import FakeTool

scenarios("../../features/viz/tool_registry.feature")


INSTALLED, REGISTRY, ERROR = "installed", "registry", "error"


@pytest.fixture
def ctx():
    return {}


@given(parsers.parse('the viz tools "{first}" and "{second}" are installed'))  # noqa: V103
def given_installed(ctx, first, second):
    ctx[INSTALLED] = [FakeTool(first, first), FakeTool(second, second)]


@given(parsers.parse('two installed viz tools of the kind "{kind}"'))  # noqa: V103
def given_same_kind(ctx, kind):
    ctx[INSTALLED] = [FakeTool("one", kind), FakeTool("two", kind)]


@when(parsers.parse('only "{name}" is enabled'))  # noqa: V103
def when_only_enabled(ctx, name):
    ctx[REGISTRY] = VizRegistry(ctx[INSTALLED], enabled=[name])


@when(parsers.parse('"{name}" is enabled'))  # noqa: V103
def when_enabled(ctx, name):
    ctx[ERROR] = _refusal(lambda: VizRegistry(ctx[INSTALLED], enabled=[name]))


@when("both are enabled with no default")  # noqa: V103
def when_both_enabled(ctx):
    ctx[ERROR] = _refusal(lambda: VizRegistry(ctx[INSTALLED]))


def _refusal(build):
    with pytest.raises(VizRegistryError) as caught:
        build()
    return str(caught.value)


@then(parsers.parse('the capabilities list "{name}"'))  # noqa: V103
def then_lists(ctx, name):
    assert name in [c["name"] for c in ctx[REGISTRY].capabilities()]


@then(parsers.parse('the capabilities do not list "{name}"'))  # noqa: V103
def then_not_listed(ctx, name):
    assert name not in [c["name"] for c in ctx[REGISTRY].capabilities()]


@then(parsers.parse('the registry refuses and names "{name}" and the installed tools'))  # noqa: V103
def then_refuses_naming(ctx, name):
    assert name in ctx[ERROR]
    assert "installed: graph, map" in ctx[ERROR]


@then(parsers.parse("the registry refuses and asks for {setting}"))  # noqa: V103
def then_refuses_asking(ctx, setting):
    assert setting in ctx[ERROR]
