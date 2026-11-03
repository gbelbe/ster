"""Steps for tests/features/cli/endpoint_basic_auth.feature."""

from __future__ import annotations

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster import endpoint_credentials as creds
from ster import sparql_endpoint as ep
from tests.support.fake_endpoint import FakeEndpoint

scenarios("../../features/cli/endpoint_basic_auth.feature")


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    monkeypatch.setattr(creds, "_FILE", tmp_path / "endpoint_credentials.json")
    state: dict = {}
    yield state
    if "server" in state:
        state["server"].close()


@given("a SPARQL endpoint that holds two concepts")  # noqa: V103
def _two_concepts(ctx):
    ctx["server"] = FakeEndpoint()


@given("a SPARQL endpoint that answers 401")  # noqa: V103
def _unauthorized(ctx):
    ctx["server"] = FakeEndpoint((401, "text/plain", b"no"))


def _load(ctx, login, password):
    source = ep.EndpointSource(ctx["server"].url, login=login, password=password)
    try:
        ep.load(source)
    except ep.EndpointError as exc:
        ctx["error"] = exc


@when(parsers.parse('I print the tree giving the login "{login}" and the password "{password}"'))  # noqa: V103
@when(
    parsers.parse(
        'I try to print the tree giving the login "{login}" and the password "{password}"'
    )
)
def _with_login(ctx, login, password):
    _load(ctx, login, password)


@when("I print the tree giving no login")  # noqa: V103
def _without_login(ctx):
    _load(ctx, None, "")


_BASIC_HEADER = 'the endpoint received a Basic Authorization header for "{login}" and "{password}"'


@then(parsers.parse(_BASIC_HEADER))  # noqa: V103
def _received_basic(ctx, login, password):
    sent = ctx["server"].requests[0]["headers"]["Authorization"]
    assert sent == creds.basic_value(login, password)


@then("the endpoint received no Authorization header")  # noqa: V103
def _received_none(ctx):
    assert "Authorization" not in ctx["server"].requests[0]["headers"]


@then(
    parsers.parse(
        'the login "{login}" and the password "{password}" are remembered for that endpoint'
    )
)
def _remembered(ctx, login, password):
    assert creds.saved(ep.display_url(ctx["server"].url)) == (login, password)


@then("no login is remembered")  # noqa: V103
def _nothing_remembered(ctx):
    assert creds.saved(ep.display_url(ctx["server"].url)) is None
