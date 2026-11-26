"""BDD step definitions for tests/features/tui/files_menu.feature."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster import store
from ster.tui.app import OntologyApp
from ster.tui.working_file_chip import WorkingFileMenu

scenarios("../../features/tui/files_menu.feature")

pytestmark = pytest.mark.tui  # noqa: V107  # pytest reads it

MENU = "#working-file-menu"
TURTLE = (
    "@prefix skos: <http://www.w3.org/2004/02/skos/core#> .\n"
    "@prefix ex: <https://example.org/t#> .\n"
    "ex:Scheme a skos:ConceptScheme .\n"
)


@pytest.fixture
def ctx(tmp_path: Path) -> dict[str, Any]:
    return {"folder": tmp_path}


@given(parsers.parse('a session on "{main}" with "{other}" read beside it'))  # noqa: V103
def a_session(ctx: dict[str, Any], main: str, other: str) -> None:
    for name in (main, other):
        (ctx["folder"] / name).write_text(TURTLE, encoding="utf-8")
    ctx["main"], ctx["other"] = ctx["folder"] / main, ctx["folder"] / other


@when("the files menu is opened")  # noqa: V103
def menu_opened(ctx: dict[str, Any]) -> None:
    async def scenario() -> None:
        main, other = ctx["main"], ctx["other"]
        app = OntologyApp(
            store.load(main, context=[other]), source=main.name, path=main, context=[other]
        )
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            app.action_working_file()
            await pilot.pause()
            menu = app.query_one(MENU, WorkingFileMenu)
            ctx["listed"] = [path.name for path in menu._paths]
            ctx["hint"] = str(menu.border_subtitle)

    asyncio.run(scenario())


@then(parsers.parse('the menu lists "{first}" and "{second}"'))  # noqa: V103
def menu_lists(ctx: dict[str, Any], first: str, second: str) -> None:
    assert ctx["listed"] == [first, second]


@then("the menu says that enter locks or unlocks a file")  # noqa: V103
def menu_hint(ctx: dict[str, Any]) -> None:
    assert ctx["hint"] == "enter lock/unlock"
