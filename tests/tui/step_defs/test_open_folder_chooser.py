"""BDD step definitions for tests/features/tui/open_folder_chooser.feature."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from textual.widgets import Button, OptionList, Static

from ster.project import Project
from ster.tui.app import OntologyApp
from ster.tui.open_files_modal import OpenFilesModal
from ster.tui.remembered_context import (
    folder_choice,
    folder_plan,
    remember_metamodel,
    remembered_context,
    remembered_unlocked,
)

scenarios("../../features/tui/open_folder_chooser.feature")

pytestmark = [pytest.mark.tui, pytest.mark.mutation]  # noqa: V107  # pytest reads it

TTL = (
    "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
    "<https://example.org/{name}> a owl:Ontology .\n"
)
_NAMES = re.compile(r'"([^"]+)"')


@pytest.fixture
def ctx(tmp_path: Path, monkeypatch) -> dict[str, Any]:
    monkeypatch.chdir(tmp_path)
    return {"folder": tmp_path}


def _names(text: str) -> list[str]:
    return _NAMES.findall(text)


def _write(folder: Path, name: str) -> None:
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(TTL.format(name=path.stem), encoding="utf-8")


def _project(ctx: dict[str, Any]) -> Project:
    return Project.load(ctx["folder"]) or Project(root=ctx["folder"])


@given(parsers.parse("a folder holding {listing}"))  # noqa: V103
def a_folder(ctx: dict[str, Any], listing: str) -> None:
    for name in _names(listing.removeprefix("only ")):
        _write(ctx["folder"], name)


@given("a folder with no RDF files")  # noqa: V103
def an_empty_folder(ctx: dict[str, Any]) -> None:
    (ctx["folder"] / "notes.txt").write_text("x", encoding="utf-8")


@given("the person already said there is no metamodel file")  # noqa: V103
def already_none(ctx: dict[str, Any]) -> None:
    project = _project(ctx)
    project.remember_metamodel(None)
    project.save()


@given(parsers.parse('"{name}" was locked last time'))  # noqa: V103
def was_locked(ctx: dict[str, Any], name: str) -> None:
    project = _project(ctx)
    project.remember_locked([ctx["folder"] / name])
    project.save()


def _modal(ctx: dict[str, Any]) -> OpenFilesModal:
    return OpenFilesModal(
        ctx["folder"],
        remembered_context,
        remembered_unlocked,
        plan=folder_plan,
        remember_metamodel=remember_metamodel,
        folder_choice=folder_choice,
    )


def _with_chooser(ctx: dict[str, Any], act) -> None:
    async def scenario() -> None:
        app = OntologyApp(None, source="x", path=ctx["folder"] / "x.ttl", progressive_startup=True)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            ctx["choice"] = "pending"
            app.push_screen(_modal(ctx), lambda choice: ctx.__setitem__("choice", choice))
            await pilot.pause()
            await act(app, pilot)

    asyncio.run(scenario())


def _box_classes(app) -> set[str]:
    """The chooser's current step; none once it has closed."""
    if not isinstance(app.screen, OpenFilesModal):
        return set()
    return set(app.screen.query_one("#of-box").classes)


async def _press(app, pilot, button: str) -> None:
    app.screen.query_one(button, Button).press()
    await pilot.pause()


@when("the file chooser is opened")  # noqa: V103
def chooser_opened(ctx: dict[str, Any]) -> None:
    async def act(app, pilot) -> None:
        ctx["classes"] = _box_classes(app)
        if "-start" in ctx["classes"]:
            ctx["all_label"] = str(app.screen.query_one("#of-all", Button).label)
            ctx["listing"] = str(app.screen.query_one("#of-start-files", Static).render())

    _with_chooser(ctx, act)


@when("the file chooser is opened and the person opens all the files")  # noqa: V103
def opened_all(ctx: dict[str, Any]) -> None:
    async def act(app, pilot) -> None:
        await _press(app, pilot, "#of-all")
        ctx["classes"] = _box_classes(app)
        if "-meta" in ctx["classes"]:
            meta = app.screen.query_one("#of-meta-list", OptionList)
            ctx["meta_options"] = [
                str(meta.get_option_at_index(i).prompt) for i in range(meta.option_count)
            ]

    _with_chooser(ctx, act)


@when(  # noqa: V103
    parsers.parse(
        'the file chooser is opened, the person opens all the files and chooses "{name}" as the metamodel'
    )
)
def chose_metamodel(ctx: dict[str, Any], name: str) -> None:
    async def act(app, pilot) -> None:
        await _press(app, pilot, "#of-all")
        meta = app.screen.query_one("#of-meta-list", OptionList)
        index = next(
            i for i in range(meta.option_count) if str(meta.get_option_at_index(i).prompt) == name
        )
        meta.highlighted = index
        meta.action_select()
        await pilot.pause()

    _with_chooser(ctx, act)


@when("the file chooser is opened, the person opens all the files and chooses no metamodel")  # noqa: V103
def chose_none(ctx: dict[str, Any]) -> None:
    async def act(app, pilot) -> None:
        await _press(app, pilot, "#of-all")
        meta = app.screen.query_one("#of-meta-list", OptionList)
        meta.highlighted = meta.option_count - 1  # "none" is the last row
        meta.action_select()
        await pilot.pause()

    _with_chooser(ctx, act)


@when("the file chooser is opened and the person chooses to pick files")  # noqa: V103
def chose_pick(ctx: dict[str, Any]) -> None:
    async def act(app, pilot) -> None:
        await _press(app, pilot, "#of-pick")
        ctx["classes"] = _box_classes(app)

    _with_chooser(ctx, act)


@then(parsers.parse("the chooser offers to open all {count:d} files of the folder"))  # noqa: V103
def offers_all(ctx: dict[str, Any], count: int) -> None:
    assert "-start" in ctx["classes"]
    assert ctx["all_label"] == f"Open all {count}"


@then(parsers.parse("it lists {listing}, all editable"))  # noqa: V103
def lists_editable(ctx: dict[str, Any], listing: str) -> None:
    lines = [line.strip() for line in ctx["listing"].splitlines() if line.strip()]
    assert lines == [f"✎ {name}" for name in _names(listing)]


@then(parsers.parse("the chooser hands back {listing}, both editable"))  # noqa: V103
def hands_back_both(ctx: dict[str, Any], listing: str) -> None:
    names = _names(listing)
    choice = ctx["choice"]
    assert [choice.first.name, *(p.name for p in choice.context)] == names
    assert [p.name for p in choice.unlocked] == names[1:]


@then(parsers.parse("the chooser hands back {listing}, all editable"))  # noqa: V103
def hands_back_all(ctx: dict[str, Any], listing: str) -> None:
    hands_back_both(ctx, listing)


@then(parsers.parse('the chooser hands back "{name}", editable'))  # noqa: V103
def hands_back_one(ctx: dict[str, Any], name: str) -> None:
    choice = ctx["choice"]
    assert (choice.first.name, choice.context, choice.unlocked) == (name, (), ())


@then("the chooser asks for the metamodel file")  # noqa: V103
def asks_metamodel(ctx: dict[str, Any]) -> None:
    assert "-meta" in ctx["classes"]
    assert ctx["choice"] == "pending"


@then(parsers.parse("it offers {listing} and none"))  # noqa: V103
def offers_and_none(ctx: dict[str, Any], listing: str) -> None:
    assert ctx["meta_options"][:-1] == _names(listing)
    assert ctx["meta_options"][-1].startswith("None")


@then(parsers.parse('"{name}" is remembered as the metamodel'))  # noqa: V103
def remembered_as_metamodel(ctx: dict[str, Any], name: str) -> None:
    project = Project.load(ctx["folder"])
    assert project is not None
    assert project.remembered_metamodel() == ctx["folder"] / name


@then("the question is not asked again")  # noqa: V103
def not_asked_again(ctx: dict[str, Any]) -> None:
    project = Project.load(ctx["folder"])
    assert project is not None
    assert (project.metamodel_answered, project.remembered_metamodel()) == (True, None)


@then(parsers.parse('"{locked}" comes back read-only and "{editable}" editable'))  # noqa: V103
def locked_and_editable(ctx: dict[str, Any], locked: str, editable: str) -> None:
    choice = ctx["choice"]
    unlocked = {p.name for p in choice.unlocked}
    assert (locked in unlocked, editable in unlocked) == (False, True)


@then("the chooser shows the file tree")  # noqa: V103
def shows_tree(ctx: dict[str, Any]) -> None:
    assert not ({"-start", "-meta", "-context"} & ctx["classes"])


async def _settle(pilot, predicate, tries: int = 200) -> None:
    for _ in range(tries):
        if predicate():
            return
        await pilot.pause(0.05)


def _start_empty_then_open_all(ctx: dict[str, Any], afterwards=None) -> None:
    async def scenario() -> None:
        app = OntologyApp(None, progressive_startup=True)
        async with app.run_test(size=(120, 40)) as pilot:
            await _settle(pilot, lambda: isinstance(app.screen, OpenFilesModal))
            app.screen.query_one("#of-all", Button).press()
            await _settle(pilot, lambda: app._loaded_successfully and not app._loading)
            if afterwards is not None:
                await afterwards(app, pilot)
            files = app.session_files()
            ctx["rows"] = [] if files is None else [(p.name, str(r)) for p, r in files.rows()]

    asyncio.run(scenario())


@when("the app starts with nothing to open and the person opens all the files")  # noqa: V103
def app_opens_all(ctx: dict[str, Any]) -> None:
    _start_empty_then_open_all(ctx)


@when(  # noqa: V103
    parsers.parse(
        'the app starts with nothing to open, the person opens all the files and locks "{name}"'
    )
)
def app_opens_all_and_locks(ctx: dict[str, Any], name: str) -> None:
    async def lock(app, pilot) -> None:
        app.toggle_lock(ctx["folder"] / name)
        await pilot.pause()

    _start_empty_then_open_all(ctx, lock)


@then(parsers.parse("the app has {listing} open, all editable"))  # noqa: V103
def app_has_open(ctx: dict[str, Any], listing: str) -> None:
    assert ctx["rows"] == [(name, "editable") for name in _names(listing)]


@then(parsers.parse('"{name}" is remembered as locked for the project'))  # noqa: V103
def remembered_locked(ctx: dict[str, Any], name: str) -> None:
    project = Project.load(ctx["folder"])
    assert project is not None
    assert project.remembered_locked() == [ctx["folder"] / name]
