"""BDD step definitions for tests/features/cli/endpoint_cli_login.feature."""

from __future__ import annotations

import base64
import io
import json
from typing import Any

import pytest
import typer
from pytest_bdd import given, parsers, scenarios, then, when

from ster import endpoint_credentials as credentials
from ster import sparql_endpoint as ep
from ster.cli import _endpoint, _login
from tests.support.fake_endpoint import FakeEndpoint

scenarios("../../features/cli/endpoint_cli_login.feature")

PASSWORD = "s3cret-value"
JSON = "application/sparql-results+json"


class _Stdin(io.StringIO):
    def __init__(self, text: str = "", *, tty: bool = False) -> None:
        super().__init__(text)
        self._tty = tty

    def isatty(self) -> bool:
        return self._tty


@pytest.fixture
def ctx(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.delenv(_login.PASSWORD_ENV, raising=False)
    monkeypatch.setattr("sys.stdin", _Stdin())
    state: dict[str, Any] = {"hidden_prompts": []}
    yield state
    if "server" in state:
        state["server"].close()


def _ask_the_endpoint(
    ctx: dict[str, Any], user: str | None, *, password_stdin: bool = False
) -> None:
    source = _endpoint.build_source(ctx["server"].url, None, None, None, None)
    try:
        source = _endpoint.with_login(source, user, password_stdin=password_stdin)
    except typer.Exit as exc:
        ctx["exit_code"] = exc.exit_code
        return
    ep.query(source, "ASK { ?s ?p ?o }", 5)


@given("an endpoint that needs a login")  # noqa: V103
def needs_login(ctx: dict[str, Any]) -> None:
    ctx["server"] = FakeEndpoint((200, JSON, json.dumps({"head": {}, "boolean": True}).encode()))


@given("STER_ENDPOINT_PASSWORD holds the password")  # noqa: V103
def env_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(_login.PASSWORD_ENV, PASSWORD)


@given(parsers.parse('ster remembers the login "{login}" for that endpoint'))  # noqa: V103
def remembers(ctx: dict[str, Any], login: str) -> None:
    credentials.remember(ep.display_url(ctx["server"].url), login, PASSWORD)


@when(parsers.parse('the reader gives the login "{login}" in a terminal and types the password'))  # noqa: V103
def prompted(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch, login: str) -> None:
    monkeypatch.setattr("sys.stdin", _Stdin(tty=True))

    def hidden(prompt: str = "") -> str:
        ctx["hidden_prompts"].append(prompt)
        return PASSWORD

    monkeypatch.setattr("getpass.getpass", hidden)
    _ask_the_endpoint(ctx, login)


@when(  # noqa: V103
    parsers.parse(
        'the reader gives the login "{login}" and --password-stdin with the password on standard input'
    )
)
def from_stdin(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch, login: str) -> None:
    monkeypatch.setattr("sys.stdin", _Stdin(f"{PASSWORD}\n"))
    _ask_the_endpoint(ctx, login, password_stdin=True)


@when(parsers.parse('the reader gives the login "{login}" with no terminal'))  # noqa: V103
def no_terminal(ctx: dict[str, Any], login: str) -> None:
    _ask_the_endpoint(ctx, login)


@when(parsers.parse('the reader gives the login "{login}" with no terminal and no password'))  # noqa: V103
def no_terminal_no_password(ctx: dict[str, Any], login: str) -> None:
    _ask_the_endpoint(ctx, login)


@when("the reader gives no login")  # noqa: V103
def no_login(ctx: dict[str, Any]) -> None:
    _ask_the_endpoint(ctx, None)


@when(parsers.parse('the reader gives the address "{address}"'))  # noqa: V103
def address_with_password(ctx: dict[str, Any], address: str) -> None:
    try:
        _endpoint.build_source(address, None, None, None, None)
    except typer.Exit as exc:
        ctx["exit_code"] = exc.exit_code


@then(parsers.parse('the endpoint receives a Basic authorization for "{login}"'))  # noqa: V103
def receives_basic(ctx: dict[str, Any], login: str) -> None:
    header = ctx["server"].requests[0]["headers"]["Authorization"]
    assert base64.b64decode(header.removeprefix("Basic ")).decode() == f"{login}:{PASSWORD}"


@then("the password was not echoed")  # noqa: V103
def not_echoed(ctx: dict[str, Any]) -> None:
    assert len(ctx["hidden_prompts"]) == 1  # asked through getpass, which shows nothing


@then("the command stops saying a password is needed")  # noqa: V103
def needs_password(ctx: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    assert ctx["exit_code"] == _exit_usage()


@then("nothing was sent to the endpoint")  # noqa: V103
def nothing_sent(ctx: dict[str, Any]) -> None:
    assert ctx["server"].requests == []


@then("the command stops saying credentials do not belong in the address")  # noqa: V103
def credentials_in_address(ctx: dict[str, Any]) -> None:
    assert ctx["exit_code"] == _exit_usage()


def _exit_usage() -> int:
    from ster.cli._exit import ExitCode  # noqa: PLC0415

    return int(ExitCode.USAGE)
