"""BDD step definitions for tests/features/desktop/tabs.feature."""

from __future__ import annotations

from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster.desktop.tabs import Tabs

scenarios("../../features/desktop/tabs.feature")

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

HOME = "http://127.0.0.1:8000/"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


def _id_of(ctx: dict[str, Any], label: str) -> int:
    return next(tab.id for tab in ctx["tabs"].tabs if tab.label == label)


@given("a new desktop window")  # noqa: V103
def new_window(ctx: dict[str, Any]) -> None:
    ctx["tabs"] = Tabs(HOME)


@given(parsers.parse('the "{label}" view is opened at "{url}"'))  # noqa: V103
@when(parsers.parse('the "{label}" view is opened at "{url}"'))  # noqa: V103
def open_view(ctx: dict[str, Any], label: str, url: str) -> None:
    ctx["tabs"].open(url, label)


@when(parsers.parse('a page is opened at "{url}"'))  # noqa: V103
def open_unnamed(ctx: dict[str, Any], url: str) -> None:
    ctx["tabs"].open(url)


@when(parsers.parse('the "{label}" tab is closed'))  # noqa: V103
def close_tab(ctx: dict[str, Any], label: str) -> None:
    ctx["closed"] = ctx["tabs"].close(_id_of(ctx, label))


@then(parsers.parse('the tabs are "{labels}"'))  # noqa: V103
def tabs_are(ctx: dict[str, Any], labels: str) -> None:
    assert [tab.label for tab in ctx["tabs"].tabs] == labels.split(", ")


@then(parsers.parse('the tab showing is "{label}"'))  # noqa: V103
def tab_showing(ctx: dict[str, Any], label: str) -> None:
    assert ctx["tabs"].active.label == label


@then("closing was refused")  # noqa: V103
def closing_refused(ctx: dict[str, Any]) -> None:
    assert ctx["closed"] is False
