"""Step definitions for features/cli/endpoint_history.feature."""

from __future__ import annotations

from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when
from typer.testing import CliRunner

from ster import endpoint_history as hist
from ster import sparql_endpoint as ep
from ster.cli import app
from tests.support.fake_endpoint import DEAD_ENDPOINT, FakeEndpoint

scenarios("../../features/cli/endpoint_history.feature")

_runner = CliRunner()


@pytest.fixture
def ctx(tmp_path, monkeypatch) -> dict[str, Any]:
    monkeypatch.setattr(ep, "_CONFIG_FILE", tmp_path / "endpoint.json")
    state: dict[str, Any] = {"servers": []}
    yield state
    for server in state["servers"]:
        server.close()


def _url(n: int) -> str:
    return f"https://e{n}.example/sparql"


@given("a SPARQL endpoint that holds two concepts")  # noqa: V103
def endpoint_with_two_concepts(ctx):
    ctx["server"] = FakeEndpoint()
    ctx["servers"].append(ctx["server"])


@given("eleven endpoints were remembered one after the other")  # noqa: V103
def eleven_endpoints(ctx):
    for n in range(hist.MAX_ENTRIES + 1):
        ep.remember_endpoint(_url(n))


@given("two endpoints were remembered")  # noqa: V103
def two_endpoints(ctx):
    ep.remember_endpoint(_url(1))
    ep.remember_endpoint(_url(2))


@when("I print the endpoint's tree")  # noqa: V103
def print_tree(ctx):
    result = _runner.invoke(app, ["show", "--endpoint", ctx["server"].url, "--plain"])
    assert result.exit_code == 0, result.output


@when("I try to print the tree of an endpoint nobody listens on")  # noqa: V103
def print_dead_tree(ctx):
    _runner.invoke(app, ["show", "--endpoint", DEAD_ENDPOINT, "--plain"])


@when("the older one is remembered again")  # noqa: V103
def remember_older(ctx):
    ep.remember_endpoint(_url(1))


@then("the endpoint is the first one remembered")  # noqa: V103
def first_remembered(ctx):
    assert ep.endpoint_history()[:1] == [ctx["server"].url]


@then("no endpoint is remembered")  # noqa: V103
def none_remembered(ctx):
    assert ep.endpoint_history() == []


@then("ten endpoints are remembered and the first one is gone")  # noqa: V103
def ten_remembered(ctx):
    history = ep.endpoint_history()
    assert len(history) == hist.MAX_ENTRIES and _url(0) not in history


@then("the older one is listed first, once")  # noqa: V103
def older_first(ctx):
    assert ep.endpoint_history() == [_url(1), _url(2)]
