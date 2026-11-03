"""BDD step definitions for tests/features/cli/endpoint_connection_check.feature."""

from __future__ import annotations

import json
from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from ster.cli import _endpoint as menu
from tests.support.fake_endpoint import FakeEndpoint

scenarios("../../features/cli/endpoint_connection_check.feature")

JSON = "application/sparql-results+json"
ASKED = "ASK { ?s ?p ?o }"


def _reply(has_data: bool):
    def reply(query: str):
        if query.lstrip().upper().startswith("ASK"):
            return 200, JSON, json.dumps({"head": {}, "boolean": has_data}).encode()
        if "GRAPH ?g" in query:
            return 200, JSON, json.dumps({"results": {"bindings": []}}).encode()
        count = {"n": {"value": "1200"}}
        return 200, JSON, json.dumps({"results": {"bindings": [count]}}).encode()

    return reply


@pytest.fixture
def ctx(monkeypatch: pytest.MonkeyPatch) -> Any:
    state: dict[str, Any] = {"opened": [], "questions": []}
    monkeypatch.setattr(menu, "show", lambda source, *_a, **_k: state["opened"].append(source))
    monkeypatch.setattr(menu, "available_memory", lambda: 8 * 1024**3)
    monkeypatch.setattr(menu, "endpoint_history", lambda: [])
    monkeypatch.setattr(menu, "saved_copy", lambda _source: None)
    monkeypatch.setattr(menu, "save_limit", lambda _limit: None)
    yield state
    if "server" in state:
        state["server"].close()


def _run(
    ctx: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
    *choices: str,
) -> None:
    replies = ["", *choices]  # the blank header, then what the reader picks
    monkeypatch.setattr(menu, "choose_endpoint", lambda _history: ctx["server"].url)
    monkeypatch.setattr(menu, "ask_login", lambda _url: (None, ""))

    def answer(prompt: str, **_options: Any) -> str:
        ctx["questions"].append(prompt)
        return replies.pop(0)

    monkeypatch.setattr("ster.ask.text", answer)
    menu.run_endpoint_interactive()
    ctx["out"], ctx["err"] = (
        capfd.readouterr()
    )  # steps run as fixtures: read it where it was written


@given("an endpoint that answers")  # noqa: V103
def answering(ctx: dict[str, Any]) -> None:
    ctx["server"] = FakeEndpoint(_reply(True))


@given("an endpoint that refuses the login")  # noqa: V103
def refusing(ctx: dict[str, Any]) -> None:
    ctx["server"] = FakeEndpoint((401, "text/plain", b"unauthorized"))


@given("an endpoint whose default graph is empty")  # noqa: V103
def empty(ctx: dict[str, Any]) -> None:
    ctx["server"] = FakeEndpoint(_reply(False))


@when("the reader opens it from the menu and stays live")  # noqa: V103
def open_live(
    ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    _run(ctx, monkeypatch, capfd, "live")


@when("the reader opens it from the menu and loads a copy")  # noqa: V103
def open_copy(
    ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    _run(ctx, monkeypatch, capfd, "copy", "default", "preview")


@when("the reader opens it from the menu")  # noqa: V103
def open_menu(
    ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    _run(ctx, monkeypatch, capfd, "live")


@then("the reader is told it is connected")  # noqa: V103
def told_connected(ctx: dict[str, Any]) -> None:
    assert "Connected to" in ctx["out"]


@then("the reader is told the default graph is empty")  # noqa: V103
def told_empty(ctx: dict[str, Any]) -> None:
    assert "empty" in ctx["out"]


@then("the endpoint received one ASK query and nothing else")  # noqa: V103
def one_ask(ctx: dict[str, Any]) -> None:
    assert [r["query"] for r in ctx["server"].requests] == [ASKED]


@then("the endpoint is opened live")  # noqa: V103
def opened_live(ctx: dict[str, Any]) -> None:
    assert ctx["opened"][0].live is True


@then("no count query reached the endpoint")  # noqa: V103
def no_count(ctx: dict[str, Any]) -> None:
    assert not any("COUNT" in r["query"] for r in ctx["server"].requests)


@then("a count query reached the endpoint after the ASK")  # noqa: V103
def count_after_ask(ctx: dict[str, Any]) -> None:
    queries = [r["query"] for r in ctx["server"].requests]
    assert queries[0] == ASKED
    assert any("COUNT" in q for q in queries[1:])


@then("the menu stops with the refusal")  # noqa: V103
def stops(ctx: dict[str, Any]) -> None:
    assert ctx["opened"] == []
    assert "401" in ctx["err"]


@then("the reader is not asked how to read it")  # noqa: V103
def not_asked(ctx: dict[str, Any]) -> None:
    assert len(ctx["questions"]) == 1  # the header, nothing after
