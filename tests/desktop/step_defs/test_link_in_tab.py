"""BDD step definitions for tests/features/desktop/link_in_tab.feature, against a real local window server."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster import host_link
from ster.desktop import serve
from tests.support.desktop_shell import HOME, state_of

scenarios("../../features/desktop/link_in_tab.feature")


pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests


@pytest.fixture
def ctx():
    context: dict[str, Any] = {}
    yield context
    if "shell" in context:
        context["shell"].stop()


def _call(url: str, payload: dict | None = None) -> int:
    data = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request(url, data=data, method="GET" if data is None else "POST")  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=3) as response:  # noqa: S310  # local test server
            return response.status
    except urllib.error.HTTPError as refused:
        return refused.code


def _id_of(ctx: dict[str, Any], label: str) -> int:
    return next(t["id"] for t in state_of(ctx["shell"])["tabs"] if t["label"] == label)


@given("the desktop window is open on ster")  # noqa: V103
def window_open(ctx: dict[str, Any]) -> None:
    ctx["shell"] = serve.start(HOME)
    ctx["opener"] = host_link.from_endpoint(ctx["shell"].open_url)


@given(parsers.parse('ster opens the "{label}" view at "{url}"'))  # noqa: V103
@when(parsers.parse('ster opens the "{label}" view at "{url}"'))  # noqa: V103
def ster_opens(ctx: dict[str, Any], label: str, url: str) -> None:
    ctx["label"], ctx["url"] = label, url
    ctx["shown"] = ctx["opener"].open(url, label)


@when(parsers.parse('a page tries to add the tab "{label}" without the secret'))  # noqa: V103
def page_without_secret(ctx: dict[str, Any], label: str) -> None:
    base = ctx["shell"].open_url.rsplit("/", 2)[0]
    ctx["status"] = _call(f"{base}/guess/open", {"url": "http://evil.example/", "label": label})


@when(parsers.parse('the person clicks the "{label}" tab'))  # noqa: V103
def click_tab(ctx: dict[str, Any], label: str) -> None:
    _call(ctx["shell"].page_url + "activate", {"id": _id_of(ctx, label)})


@when(parsers.parse('the person closes the "{label}" tab'))  # noqa: V103
def close_tab(ctx: dict[str, Any], label: str) -> None:
    _call(ctx["shell"].page_url + "close", {"id": _id_of(ctx, label)})


@then(parsers.parse('the window shows the tabs "{labels}"'))  # noqa: V103
def shows_tabs(ctx: dict[str, Any], labels: str) -> None:
    assert [t["label"] for t in state_of(ctx["shell"])["tabs"]] == labels.split(", ")


@then(parsers.parse('the "{label}" tab is the one showing'))  # noqa: V103
def tab_showing(ctx: dict[str, Any], label: str) -> None:
    state = state_of(ctx["shell"])
    assert state["active"] == _id_of(ctx, label)


@then("ster is told the link was not shown")  # noqa: V103
def not_shown(ctx: dict[str, Any]) -> None:
    assert ctx["shown"] is False


@then(parsers.parse('ster says "{message}"'))  # noqa: V103
def ster_says(ctx: dict[str, Any], message: str) -> None:
    what = ctx["label"]
    said = (
        ctx["opener"].opened(what, ctx["url"])
        if ctx["shown"]
        else ctx["opener"].refused(f"the {what.lower()}")
    )
    assert said == message
