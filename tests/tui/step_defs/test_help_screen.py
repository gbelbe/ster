"""BDD step definitions for tests/features/tui/help_screen.feature."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from textual.widgets import Static

from ster import store
from ster.nav.actions import FOOTER_LIMIT
from ster.tui.app import OntologyApp

from ..unit.test_tui_data import DEMO

scenarios("../../features/tui/help_screen.feature")


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@given("ster is showing an ontology")  # noqa: V103  # pytest-bdd step, collected by decorator
def showing_an_ontology(ctx: dict[str, Any]) -> None:
    ctx["taxonomy"] = store.load(DEMO)


@when("the help is opened")  # noqa: V103  # pytest-bdd step, collected by decorator
def open_help(ctx: dict[str, Any]) -> None:
    async def scenario() -> None:
        app = OntologyApp(ctx["taxonomy"], source="demo.ttl")
        async with app.run_test(size=(120, 60)) as pilot:
            await pilot.pause()
            await pilot.press("question_mark")
            await pilot.pause()
            ctx["help"] = str(app.screen.query_one("#help-box Static", Static).render())

    asyncio.run(scenario())


def _footer(ctx: dict[str, Any]) -> list[str]:
    async def scenario() -> list[str]:
        app = OntologyApp(ctx["taxonomy"], source="demo.ttl")
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            shown = [
                b.binding.description for b in app.screen.active_bindings.values() if b.binding.show
            ]
            return list(dict.fromkeys(name for name in shown if name))  # one key may have two names

    return asyncio.run(scenario())


@then(parsers.parse('the help lists the "{menu}" menu with "{label}" on "{key}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def help_lists(ctx: dict[str, Any], menu: str, label: str, key: str) -> None:
    text = ctx["help"]
    assert menu in text
    line = next(line for line in text.splitlines() if label in line)
    assert line.split()[0] == key


@then(parsers.parse('the footer shows "{names}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def footer_shows(ctx: dict[str, Any], names: str) -> None:
    shown = _footer(ctx)

    assert [name for name in shown if name in names] == names.split(", ")
    assert len(shown) <= FOOTER_LIMIT
