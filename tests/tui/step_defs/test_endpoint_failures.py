"""Step definitions for features/cli/endpoint_failures.feature."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from typer.testing import CliRunner

from ster import sparql_endpoint as ep
from ster.cli import app
from ster.cli._exit import ExitCode
from ster.tui.app import OntologyApp
from tests.support.fake_endpoint import DEAD_ENDPOINT, FakeEndpoint

scenarios("../../features/cli/endpoint_failures.feature")

RESULT = "result"  # the keys of what a scenario holds
SCREEN = "screen"
SERVER = "server"
UNKNOWN_HOST = "http://no-such-host.invalid/sparql"  # .invalid never resolves (RFC 6761)


@pytest.fixture
def state(tmp_path, monkeypatch) -> dict[str, Any]:
    monkeypatch.setattr(ep, "_CONFIG_FILE", tmp_path / "endpoint.json")
    held: dict[str, Any] = {}
    yield held
    if SERVER in held:
        held[SERVER].close()


@given(parsers.parse("an endpoint that answers {status:d}"))  # noqa: V103
def endpoint_answering(state, status):
    state[SERVER] = FakeEndpoint((status, "text/plain", b"refused"))
    state["url"] = state[SERVER].url


@given("an endpoint on a host name that does not exist")  # noqa: V103
def endpoint_unknown_host(state):
    state["url"] = UNKNOWN_HOST


@given("the endpoint is down")  # noqa: V103
def endpoint_down(state):
    state["url"] = DEAD_ENDPOINT


@when("I print the endpoint's tree")  # noqa: V103
def print_tree(state):
    state[RESULT] = CliRunner().invoke(app, ["show", "--endpoint", state["url"], "--plain"])


@then(parsers.parse('the command fails and says to check "{advice}"'))  # noqa: V103
def failed_with_advice(state, advice):
    assert state[RESULT].exit_code == ExitCode.FILE
    assert advice in " ".join(state[RESULT].output.split())  # the terminal wraps long lines


@when("I open the unreachable endpoint in the viewer")  # noqa: V103
def open_unreachable(state, monkeypatch):
    shown: list[str] = []
    monkeypatch.setattr(OntologyApp, "_set_loading_message", lambda _s, text: shown.append(text))
    viewer = OntologyApp(
        None,
        source=state["url"],
        progressive_startup=True,
        loader=ep.loader_for(ep.EndpointSource(state["url"])),
    )

    async def scenario():
        async with viewer.run_test(size=(100, 30)) as pilot:
            for _ in range(200):
                if not viewer._loading:
                    break
                await pilot.pause(0.05)

    asyncio.run(scenario())
    state[SCREEN] = shown[-1]


@then("the loading screen says the endpoint could not be reached and what to check")  # noqa: V103
def screen_names_the_cause(state):
    assert "Could not reach" in state[SCREEN]
    assert "nothing is listening on that port. Check:" in state[SCREEN]
    assert "Press q to quit" in state[SCREEN]
