"""BDD step definitions for tests/features/tui/open_in_editor.feature."""

from __future__ import annotations

import asyncio
import stat
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster import editor_extension, editor_launch, lsp_setup, paths, store
from ster.tui.app import OntologyApp
from ster.tui.choice_modal import ChoiceModal
from ster.tui.instructions_modal import InstructionsModal
from ster.tui.lint import NoLint

from ..unit.test_tui_data import DEMO

pytestmark = [pytest.mark.tui, pytest.mark.mutation]  # noqa: V107  # pytest reads it

scenarios("../../features/tui/open_in_editor.feature")

_ESCAPE = "escape"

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
    monkeypatch.setenv(
        paths.CONFIG_HOME_ENV, str(tmp_path / "config")
    )  # where the extension is written
    _stand_in_for_the_extension(monkeypatch, state := {"set_up": []})
    return {
        "extension": state,
        "commands": commands,
        "project": project,
        "path": None,
        "told": [],
        "choice": None,
        "offered": [],
        "monkeypatch": monkeypatch,
    }


class _Lint(NoLint):
    """No lint but for this key: where its program is."""

    def server_program(self) -> Path | None:
        return state_of["server"]


state_of: dict[str, Any] = {}


def _stand_in_for_the_extension(monkeypatch: pytest.MonkeyPatch, state: dict[str, Any]) -> None:
    """What the editors have, what Node.js is there and what the setup does: nothing real is asked or run."""
    state.update(missing=False, node=True, problem=None, real=False)
    real = (editor_extension.is_missing, editor_extension.missing_tools, editor_extension.set_up)
    state_of.clear()
    state_of["server"] = Path("/opt/ster/turtle-lsp")
    state["lint"] = state_of
    monkeypatch.setattr(
        editor_extension,
        "is_missing",
        lambda command, run=editor_extension.run_command: (
            real[0](command, run) if state["real"] else state["missing"]
        ),
    )

    def missing_tools(which=None):  # noqa: ANN001, ANN202
        if state["real"]:
            return real[1](which)
        return [] if state["node"] else ["npm", "npx"]

    monkeypatch.setattr(editor_extension, "missing_tools", missing_tools)

    def set_up(editor, command, folder, server, *how):  # noqa: ANN001, ANN002, ANN202
        if state["real"]:
            return real[2](editor, command, folder, server, *how)
        state["set_up"].append((editor.label, command, server))
        return state["problem"]

    monkeypatch.setattr(editor_extension, "set_up", set_up)
    monkeypatch.setattr("ster.tui.lint.current", lambda: _Lint())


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


@given(parsers.parse("{label} is installed as an application but its command is not on PATH"))  # noqa: V103  # pytest-bdd step, collected by decorator
def installed_not_on_path(ctx: dict[str, Any], tmp_path: Path, label: str) -> None:
    editor = next(e for e in editor_launch.CODE_EDITORS if e.label == label)
    applications = tmp_path / "Applications"
    command = applications / editor.in_applications[0]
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
            if any(
                "Writing the extension" in note for note in ctx["told"]
            ):  # a setup says several things
                await settle(
                    pilot,
                    lambda: any(
                        "Opened" in n.message or "Could not set up" in n.message
                        for n in app._notifications
                    ),
                )
                ctx["told"] = [note.message for note in app._notifications]
            # A command that started runs on its own: wait for the file each fake command writes.
            if any("Opened" in note for note in ctx["told"]):
                await settle(pilot, lambda: bool(list(ctx["commands"].glob("*.started"))))

    asyncio.run(scenario())


async def _offer(app: OntologyApp, pilot: Any, ctx: dict[str, Any], settle: Any) -> bool:
    """Answer the choice of editor as the scenario says; True when ster goes on to say something."""
    ready = lambda: isinstance(app.screen, ChoiceModal) and bool(app.screen.query("Button"))  # noqa: E731
    assert await settle(pilot, ready)  # the screen is active before its buttons mount
    buttons = {str(b.label): b for b in app.screen.query("Button")}
    ctx["offered"] = list(buttons)
    choice = ctx["choice"]
    if choice is None:
        return False
    if choice == _ESCAPE:
        await pilot.press("escape")
        await pilot.pause()
        return False
    await pilot.click(f"#{buttons[choice].id}")
    return True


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
    editors = {e.program for e in editor_launch.CODE_EDITORS}
    on_path = [c for c in ctx["commands"].iterdir() if c.name in editors]
    if len(on_path) > 1:  # several editors: ster asks which one
        return await _offer(app, pilot, ctx, settle)
    code = ctx["commands"] / "code"
    if (
        code.exists()
        and state_of["server"]
        and not editor_extension.missing_tools()
        and editor_extension.is_missing(str(code))
    ):
        return await _offer(
            app, pilot, ctx, settle
        )  # the editor lacks the extension: ster offers to set it up
    return True


async def _call(app: OntologyApp, pilot: Any, ctx: dict[str, Any], settle: Any) -> bool:
    app.action_open_editor()  # the key stands aside without a file; the action must still answer
    await pilot.pause()
    return True


@when("e is pressed")  # noqa: V103  # pytest-bdd step, collected by decorator
def press(ctx: dict[str, Any], settle: Any) -> None:
    _drive(ctx, settle, _press)


@when(parsers.parse('e is pressed and "{label}" is chosen'))  # noqa: V103  # pytest-bdd step, collected by decorator
def press_and_choose(ctx: dict[str, Any], settle: Any, label: str) -> None:
    ctx["choice"] = label
    _drive(ctx, settle, _press)


@when("e is pressed and escape is pressed")  # noqa: V103  # pytest-bdd step, collected by decorator
def press_and_escape(ctx: dict[str, Any], settle: Any) -> None:
    ctx["choice"] = _ESCAPE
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


@then(parsers.parse('ster offers "{first}" and "{second}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def offers(ctx: dict[str, Any], first: str, second: str) -> None:
    assert ctx["offered"] == [first, second]


@then(parsers.parse('ster shows steps that include "{first}" and "{second}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def shows_steps(ctx: dict[str, Any], first: str, second: str) -> None:
    assert first in ctx["steps"]
    assert second in ctx["steps"]


@then("the steps include the command inside the application")  # noqa: V103  # pytest-bdd step, collected by decorator
def steps_name_the_command(ctx: dict[str, Any]) -> None:
    assert ctx["application_command"] in ctx["steps"]


@given("VS Code has turtle-lsp's extension")  # noqa: V103  # pytest-bdd step, collected by decorator
def has_extension(ctx: dict[str, Any]) -> None:
    ctx["extension"]["missing"] = False


@given("VS Code lacks turtle-lsp's extension")  # noqa: V103  # pytest-bdd step, collected by decorator
def lacks_extension(ctx: dict[str, Any]) -> None:
    ctx["extension"]["missing"] = True


@given("Node.js is not installed")  # noqa: V103  # pytest-bdd step, collected by decorator
def no_node(ctx: dict[str, Any]) -> None:
    ctx["extension"]["node"] = False


@given("ster has no turtle-lsp program")  # noqa: V103  # pytest-bdd step, collected by decorator
def no_program() -> None:
    state_of["server"] = None


@given(parsers.parse('the setup fails with "{problem}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def setup_fails(ctx: dict[str, Any], problem: str) -> None:
    ctx["extension"]["problem"] = problem


@then("the extension was not set up")  # noqa: V103  # pytest-bdd step, collected by decorator
def not_set_up(ctx: dict[str, Any]) -> None:
    assert ctx["extension"]["set_up"] == []


@then(parsers.parse('the extension was set up in "{label}" with the program of turtle-lsp'))  # noqa: V103  # pytest-bdd step, collected by decorator
def set_up_with_program(ctx: dict[str, Any], label: str) -> None:
    assert ctx["extension"]["set_up"] == [
        (label, str(ctx["commands"] / "code"), "/opt/ster/turtle-lsp")
    ]
    assert lsp_setup.editor_by_label(label) is not None


# An editor command that answers the way the real one does: what it lists, what it is given to install, and the folder.
_EDITOR_THAT_LISTS = (
    "#!/bin/sh\n"
    'case "$1" in\n'
    '  --list-extensions) cat "$0.extensions" 2>/dev/null; exit 0;;\n'
    '  --install-extension) printf \'%s\' "$2" > "$0.installed"; exit 0;;\n'
    "esac\n" + _STARTED_BY.split("\n", 1)[1]
)


def _program(ctx: dict[str, Any], name: str, text: str) -> Path:
    command = ctx["commands"] / name
    command.write_text(text)
    command.chmod(command.stat().st_mode | stat.S_IXUSR)
    return command


@given('the "code" command lists and installs extensions')  # noqa: V103  # pytest-bdd step, collected by decorator
def editor_that_lists(ctx: dict[str, Any]) -> None:
    _program(ctx, "code", _EDITOR_THAT_LISTS)
    ctx["extension"]["real"] = (
        True  # the module under test runs, against this command and the programs below
    )


@given("the editor already lists turtle-lsp's extension")  # noqa: V103  # pytest-bdd step, collected by decorator
def editor_lists_it(ctx: dict[str, Any]) -> None:
    (ctx["commands"] / "code.extensions").write_text("ms-python.python\nlocal.turtle-lsp-ster\n")


_LOGGED = '#!/bin/sh\nprintf \'%s\' "$*" > "$0.calls"\n'


@given("npm and npx are on PATH")  # noqa: V103  # pytest-bdd step, collected by decorator
def node_on_path(ctx: dict[str, Any]) -> None:
    _program(ctx, "npm", _LOGGED)
    _program(ctx, "npx", _LOGGED)


@given(parsers.parse('npm and npx are on PATH but npm fails with "{message}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def npm_fails(ctx: dict[str, Any], message: str) -> None:
    _program(ctx, "npm", f'{_LOGGED}echo "{message}" >&2\nexit 1\n')
    _program(ctx, "npx", _LOGGED)


@then("the extension was written with the program of turtle-lsp")  # noqa: V103  # pytest-bdd step, collected by decorator
def extension_written(ctx: dict[str, Any]) -> None:
    folder = editor_extension.extension_folder("vscode")
    assert (folder / "extension.js").is_file()
    assert '"default": "/opt/ster/turtle-lsp"' in (folder / "package.json").read_text()


@then("npm installed its dependencies, npx built the extension and the editor installed it")  # noqa: V103  # pytest-bdd step, collected by decorator
def commands_ran(ctx: dict[str, Any]) -> None:
    commands = ctx["commands"]
    assert (commands / "npm.calls").read_text() == "install --no-audit --no-fund"
    assert (commands / "npx.calls").read_text() == (
        "--yes @vscode/vsce package --allow-missing-repository"
    )
    installed = Path((commands / "code.installed").read_text())
    assert installed == editor_extension.extension_folder("vscode") / lsp_setup.VSCODE_PACKAGE_FILE


@then("nothing was built or installed")  # noqa: V103  # pytest-bdd step, collected by decorator
def nothing_ran(ctx: dict[str, Any]) -> None:
    commands = ctx["commands"]
    assert not (commands / "npx.calls").exists()
    assert not (commands / "code.installed").exists()
