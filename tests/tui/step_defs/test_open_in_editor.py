"""BDD step definitions for tests/features/tui/open_in_editor.feature."""

from __future__ import annotations

import asyncio
import stat
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster import editor_launch, store
from ster.tui.app import OntologyApp
from ster.tui.instructions_modal import InstructionsModal

from ..unit.test_tui_data import DEMO

pytestmark = [pytest.mark.tui, pytest.mark.mutation]  # noqa: V107  # pytest reads it

scenarios("../../features/tui/open_in_editor.feature")

# Written whole, then moved into place: a file that exists is a file that is complete.
_STARTED_BY = '#!/bin/sh\nprintf \'%s\' "$1" > "$0.tmp" && /bin/mv "$0.tmp" "$0.started"\n'


@pytest.fixture
def ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """A folder of fake editor commands that is the whole of PATH, and a file to open."""
    commands = tmp_path / "commands"
    commands.mkdir()
    monkeypatch.setattr(  # a real editor on this machine must not answer
        "ster.editor_launch.shutil.which", lambda program: _found(commands, program)
    )
    monkeypatch.setattr("ster.editor_launch.APPLICATION_FOLDERS", ())
    project = tmp_path / "project"
    project.mkdir()
    return {
        "commands": commands,
        "project": project,
        "path": None,
        "told": [],
        "monkeypatch": monkeypatch,
    }


def _found(commands: Path, program: str) -> str | None:
    command = commands / program
    return str(command) if command.exists() else None


@given("ster has a file open")  # noqa: V103  # pytest-bdd step, collected by decorator
def file_open(ctx: dict[str, Any]) -> None:
    source = ctx["project"] / "onto.ttl"
    source.write_text(Path(DEMO).read_text())
    ctx["path"] = source


@given("ster has no file open")  # noqa: V103  # pytest-bdd step, collected by decorator
def no_file() -> None:
    """The context starts with none."""


@given(parsers.parse('the "{program}" command is on PATH'))  # noqa: V103  # pytest-bdd step, collected by decorator
def command_on_path(ctx: dict[str, Any], program: str) -> None:
    command = ctx["commands"] / program
    command.write_text(_STARTED_BY)
    command.chmod(command.stat().st_mode | stat.S_IXUSR)


@given(parsers.parse('the "{program}" command is on PATH but cannot be run'))  # noqa: V103  # pytest-bdd step, collected by decorator
def command_not_runnable(ctx: dict[str, Any], program: str) -> None:
    (ctx["commands"] / program).write_text(_STARTED_BY)  # no execute permission


_CODE_IN_APPLICATION = "Visual Studio Code.app/Contents/Resources/app/bin/code"


@given("VS Code is installed as an application but its command is not on PATH")  # noqa: V103  # pytest-bdd step, collected by decorator
def installed_not_on_path(ctx: dict[str, Any], tmp_path: Path) -> None:
    applications = tmp_path / "Applications"
    command = applications / _CODE_IN_APPLICATION
    command.parent.mkdir(parents=True)
    command.write_text("#!/bin/sh\n")
    command.chmod(0o755)
    ctx["monkeypatch"].setattr(editor_launch, "APPLICATION_FOLDERS", (applications,))
    ctx["application_command"] = str(command)


@given("no code editor command is on PATH")  # noqa: V103  # pytest-bdd step, collected by decorator
def no_command() -> None:
    """The folder of commands starts empty."""


def _drive(ctx: dict[str, Any], settle: Any, act: Any) -> None:
    """Run the app on the context's file (or none), do *act* with it, and note what ster said."""

    async def scenario() -> None:
        path = ctx["path"]
        taxonomy = store.load(path if path is not None else DEMO)
        app = OntologyApp(taxonomy, source="onto.ttl", path=path)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            if not await act(
                app, pilot, ctx, settle
            ):  # ster is not expected to say anything: do not wait for it
                return
            ctx["told"] = await _notices(app, pilot, settle)
            # A command that started runs on its own: wait for the file each fake command writes.
            if any("Opened" in note for note in ctx["told"]):
                await settle(pilot, lambda: bool(list(ctx["commands"].glob("*.started"))))

    asyncio.run(scenario())


async def _press(app: OntologyApp, pilot: Any, ctx: dict[str, Any], settle: Any) -> bool:
    """Press the key; True when ster is expected to answer (without a file the key stands aside)."""
    await pilot.press("e")
    await pilot.pause()
    if app._path is None:
        return False
    if ctx.get(
        "application_command"
    ):  # no command on PATH, an application: ster shows how to put it there
        assert await settle(pilot, lambda: isinstance(app.screen, InstructionsModal))
        ctx["steps"] = app.screen._text
        return False
    return True


async def _call(app: OntologyApp, pilot: Any, ctx: dict[str, Any], settle: Any) -> bool:
    app.action_open_editor()  # the key stands aside without a file; the action must still answer
    await pilot.pause()
    return True


@when("e is pressed")  # noqa: V103  # pytest-bdd step, collected by decorator
def press(ctx: dict[str, Any], settle: Any) -> None:
    _drive(ctx, settle, _press)


@when("the open-editor action is run")  # noqa: V103  # pytest-bdd step, collected by decorator
def run_action(ctx: dict[str, Any], settle: Any) -> None:
    _drive(ctx, settle, _call)


async def _notices(app: OntologyApp, pilot: Any, settle: Any) -> list[str]:
    """What ster said, read as soon as it has said something (a notice goes away after a few seconds)."""
    await settle(pilot, lambda: bool(app._notifications))
    return [note.message for note in app._notifications]


def _started(ctx: dict[str, Any], program: str) -> Path:
    return ctx["commands"] / f"{program}.started"


@then(parsers.parse('"{program}" was started with the folder of the file'))  # noqa: V103  # pytest-bdd step, collected by decorator
def started_with_folder(ctx: dict[str, Any], program: str) -> None:
    assert _started(ctx, program).read_text() == str(ctx["project"].resolve())


@then(parsers.parse('"{program}" was not started'))  # noqa: V103  # pytest-bdd step, collected by decorator
def not_started(ctx: dict[str, Any], program: str) -> None:
    assert not _started(ctx, program).exists()


@then(parsers.parse('ster says "{first}" and "{second}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def says(ctx: dict[str, Any], first: str, second: str) -> None:
    assert any(first in note and second in note for note in ctx["told"]), ctx["told"]


@then("the folder holds no ontology.yml")  # noqa: V103  # pytest-bdd step, collected by decorator
def no_project_file(ctx: dict[str, Any]) -> None:
    assert not (ctx["project"] / "ontology.yml").exists()


@then(parsers.parse('ster shows steps that include "{first}" and "{second}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def shows_steps(ctx: dict[str, Any], first: str, second: str) -> None:
    assert first in ctx["steps"]
    assert second in ctx["steps"]


@then("the steps include the command inside the application")  # noqa: V103  # pytest-bdd step, collected by decorator
def steps_name_the_command(ctx: dict[str, Any]) -> None:
    assert ctx["application_command"] in ctx["steps"]
