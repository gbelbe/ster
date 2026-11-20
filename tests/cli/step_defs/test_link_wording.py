"""BDD step definitions for tests/features/cli/link_wording.feature, against the real system-browser adapter."""

from __future__ import annotations

import webbrowser
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster.browser import SystemBrowser

scenarios("../../features/cli/link_wording.feature")


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@given("the system browser opens links")  # noqa: V103
def browser_opens(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(webbrowser, "open", lambda url: True)


@given("the system browser opens nothing")  # noqa: V103
def browser_opens_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(webbrowser, "open", lambda url: False)


@when(parsers.parse('ster opens the "{label}" view at "{url}"'))  # noqa: V103
def ster_opens(ctx: dict[str, Any], label: str, url: str) -> None:
    ctx["label"], ctx["url"] = label, url
    ctx["shown"] = SystemBrowser().open(url, label)


@then(parsers.parse('ster says "{message}"'))  # noqa: V103
def ster_says(ctx: dict[str, Any], message: str) -> None:
    opener = SystemBrowser()
    said = (
        opener.opened(ctx["label"], ctx["url"])
        if ctx["shown"]
        else opener.refused(f"the {ctx['label'].lower()}")
    )
    assert said == message
