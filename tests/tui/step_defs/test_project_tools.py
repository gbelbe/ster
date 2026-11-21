"""BDD step definitions for tests/features/tui/project_tools.feature."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster import store
from ster.compose_tools import ProjectFiles
from ster.nav.actions import Menu
from ster.store import _cache
from ster.tui import project_tools
from ster.tui.app import OntologyApp
from ster.tui.menu_bar import MenuDrop

from ..unit.test_tui_data import DEMO

scenarios("../../features/tui/project_tools.feature")

CLEARED = 3


class FakeTools:
    """Records what the menu asked for."""

    def __init__(self, fails_with: str | None = None) -> None:
        self.copies: list[tuple[Path, Path]] = []
        self.cleared = 0
        self.workflows: list[Path] = []
        self.fails_with = fails_with

    def save_copy(self, source: Path, destination: Path) -> str:
        if self.fails_with:
            raise ValueError(self.fails_with)
        self.copies.append((source, destination))
        return f"Saved a copy as {destination.name}"

    def clear_saved_graphs(self) -> str:
        self.cleared += 1
        return f"Cleared {CLEARED} saved files."

    def create_ci_workflow(self, folder: Path) -> str:
        self.workflows.append(folder)
        return "Created .github/workflows/taxonomy-ci.yml"


@pytest.fixture
def ctx(tmp_path: Path) -> dict[str, Any]:
    tools = FakeTools()
    project_tools.install(tools)
    yield {"tools": tools, "folder": tmp_path, "notices": [], "greyed": {}}
    project_tools.install(None)


@given("ster has a file open")  # noqa: V103  # pytest-bdd step, collected by decorator
def file_open(ctx: dict[str, Any]) -> None:
    source = ctx["folder"] / "onto.ttl"
    source.write_text(Path(DEMO).read_text() if Path(DEMO).is_file() else "")
    ctx["source"] = source


@given("the real tools are installed")  # noqa: V103  # pytest-bdd step, collected by decorator
def real_tools(ctx: dict[str, Any]) -> None:
    project_tools.install(ProjectFiles())


@given(parsers.parse("{count:d} saved graph files exist"))  # noqa: V103  # pytest-bdd step, collected by decorator
def saved_graphs(count: int, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_cache, "clear_merged_caches", lambda: count)


@given(parsers.parse('a file named "{name}" already exists next to it'))  # noqa: V103  # pytest-bdd step, collected by decorator
def file_exists(ctx: dict[str, Any], name: str) -> None:
    (ctx["folder"] / name).write_text("keep me")


@given("ster has no file open")  # noqa: V103  # pytest-bdd step, collected by decorator
def no_file(ctx: dict[str, Any]) -> None:
    ctx["source"] = None


@given(parsers.parse('saving a copy fails with "{message}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def saving_fails(ctx: dict[str, Any], message: str) -> None:
    ctx["tools"].fails_with = message


def _drive(ctx: dict[str, Any], steps: Any) -> None:
    async def scenario() -> None:
        source = ctx["source"]
        taxonomy = store.load(source) if source else store.load(DEMO)
        app = OntologyApp(taxonomy, source="onto.ttl", path=source)
        async with app.run_test(size=(120, 40)) as pilot:
            app.notify = lambda msg, **kw: ctx["notices"].append(str(msg))  # type: ignore[method-assign]
            await pilot.pause()
            await steps(app, pilot)

    asyncio.run(scenario())


@when(parsers.parse('"{entry}" is chosen and the proposed name is accepted'))  # noqa: V103  # pytest-bdd step, collected by decorator
def choose_and_accept(ctx: dict[str, Any], entry: str) -> None:
    async def steps(app: OntologyApp, pilot: Any) -> None:
        await app.run_action("save_copy")
        await pilot.pause()
        await pilot.press("enter")
        await pilot.pause()

    _drive(ctx, steps)


@when(parsers.parse('"{entry}" is chosen and confirmed'))  # noqa: V103  # pytest-bdd step, collected by decorator
def choose_and_confirm(ctx: dict[str, Any], entry: str) -> None:
    async def steps(app: OntologyApp, pilot: Any) -> None:
        await app.run_action("clear_saved_graphs")
        await pilot.pause()
        await pilot.click("#opt-yes")
        await pilot.pause()

    _drive(ctx, steps)


@when(parsers.parse('"{entry}" is chosen and declined'))  # noqa: V103  # pytest-bdd step, collected by decorator
def choose_and_decline(ctx: dict[str, Any], entry: str) -> None:
    async def steps(app: OntologyApp, pilot: Any) -> None:
        await app.run_action("clear_saved_graphs")
        await pilot.pause()
        await pilot.click("#opt-no")
        await pilot.pause()

    _drive(ctx, steps)


@when(parsers.parse('"{entry}" is chosen'))  # noqa: V103  # pytest-bdd step, collected by decorator
def choose(ctx: dict[str, Any], entry: str) -> None:
    async def steps(app: OntologyApp, pilot: Any) -> None:
        await app.run_action("create_ci_workflow")
        await pilot.pause()

    _drive(ctx, steps)


@when(parsers.parse('the menu bar is opened on "{title}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def open_menu(ctx: dict[str, Any], title: str) -> None:
    async def steps(app: OntologyApp, pilot: Any) -> None:
        app.open_menu([m.value for m in Menu].index(title))
        await pilot.pause()
        drop = app.query_one(MenuDrop)
        ctx["greyed"] = {
            str(o.prompt).splitlines()[0].split("  ")[0].strip(): o.disabled for o in drop.options
        }

    _drive(ctx, steps)


@then(parsers.parse('a copy is saved next to the file as "{name}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def copy_saved(ctx: dict[str, Any], name: str) -> None:
    assert ctx["tools"].copies == [(ctx["source"], ctx["folder"] / name)]


@then(parsers.parse('ster says "{message}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def ster_says(ctx: dict[str, Any], message: str) -> None:
    assert ctx["notices"] == [message]


@then("nothing is cleared")  # noqa: V103  # pytest-bdd step, collected by decorator
def nothing_cleared(ctx: dict[str, Any]) -> None:
    assert ctx["tools"].cleared == 0


@then("the workflow is created in the file's folder")  # noqa: V103  # pytest-bdd step, collected by decorator
def workflow_created(ctx: dict[str, Any]) -> None:
    assert ctx["tools"].workflows == [ctx["folder"]]


@then(parsers.parse('the entry "{label}" is greyed out'))  # noqa: V103  # pytest-bdd step, collected by decorator
def entry_greyed(ctx: dict[str, Any], label: str) -> None:
    assert ctx["greyed"][label] is True


@then(parsers.parse('the file "{name}" exists next to it'))  # noqa: V103  # pytest-bdd step, collected by decorator
def file_written(ctx: dict[str, Any], name: str) -> None:
    assert (ctx["folder"] / name).is_file()
