"""BDD step definitions for tests/features/tui/lsp_setup.feature."""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster import lsp_setup, paths, store
from ster.tui import lint
from ster.tui.app import OntologyApp
from ster.tui.choice_modal import ChoiceModal
from ster.tui.instructions_modal import InstructionsModal

from ..unit.test_tui_data import DEMO

pytestmark = [pytest.mark.tui, pytest.mark.mutation]  # noqa: V107  # pytest reads it

scenarios("../../features/tui/lsp_setup.feature")


class _LintWithProgram(lint.NoLint):
    """A lint that is not active but knows where the program is: all the setup asks of it."""

    def __init__(self, program: Path | None) -> None:
        self._program = program

    def server_program(self) -> Path | None:
        return self._program


@pytest.fixture
def ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    monkeypatch.setenv(paths.CONFIG_HOME_ENV, str(tmp_path / "config"))
    monkeypatch.setattr(lint, "_installed", _LintWithProgram(None))
    return {"folder": tmp_path, "offered": [], "text": None}


@given("ster has a file open")  # noqa: V103  # pytest-bdd step, collected by decorator
def file_open(ctx: dict[str, Any]) -> None:
    source = ctx["folder"] / "onto.ttl"
    source.write_text(Path(DEMO).read_text())
    ctx["source"] = source


@given(parsers.parse('turtle-lsp is at "{where}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def program_found(monkeypatch: pytest.MonkeyPatch, where: str) -> None:
    monkeypatch.setattr(lint, "_installed", _LintWithProgram(Path(where)))


@given("turtle-lsp is not found")  # noqa: V103  # pytest-bdd step, collected by decorator
def program_missing() -> None:
    """The fixture already hides it."""


def _drive(ctx: dict[str, Any], settle: Any, pick: str | None) -> None:
    async def scenario() -> None:
        app = OntologyApp(store.load(ctx["source"]), source="onto.ttl", path=ctx["source"])
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            await app.run_action("lsp_setup")
            # The screen is active before its buttons mount, so wait for the buttons.
            assert await settle(
                pilot,
                lambda: isinstance(app.screen, ChoiceModal) and bool(app.screen.query("Button")),
            )
            ctx["offered"] = [str(b.label) for b in app.screen.query("Button")]
            if pick is not None:
                await pilot.click(f"#opt-{pick}")
                assert await settle(pilot, lambda: isinstance(app.screen, InstructionsModal))
                ctx["text"] = app.screen._text

    asyncio.run(scenario())


@when(parsers.parse('the Settings entry "{entry}" is chosen'))  # noqa: V103  # pytest-bdd step, collected by decorator
def chosen(ctx: dict[str, Any], settle: Any, entry: str) -> None:
    ctx.update(entry=entry, settle=settle, pick=None)


@when(parsers.parse('"{label}" is picked'))  # noqa: V103  # pytest-bdd step, collected by decorator
def picked(ctx: dict[str, Any], label: str) -> None:
    ctx["pick"] = next(e.id for e in lsp_setup.EDITORS if e.label == label)


def _run(ctx: dict[str, Any]) -> dict[str, Any]:
    """Drive the app once, with whatever the steps before chose, the first time a result is asked for."""
    if not ctx.get("ran"):
        ctx["ran"] = True
        _drive(ctx, ctx["settle"], ctx["pick"])
    return ctx


@then(parsers.parse("the editors offered are {names}"))  # noqa: V103  # pytest-bdd step, collected by decorator
def offered(ctx: dict[str, Any], names: str) -> None:
    assert _run(ctx)["offered"] == re.findall(r'"([^"]+)"', names)


def _editor_folder(ctx: dict[str, Any], editor: str) -> Path:
    return ctx["folder"] / "config" / "lsp" / editor


@then(parsers.parse('the extension is written in ster\'s folder for "{editor}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def written(ctx: dict[str, Any], editor: str) -> None:
    _run(ctx)
    folder = _editor_folder(ctx, editor)
    program = (
        lint.current().server_program()
    )  # the extension carries it as the default of its setting
    expected = lsp_setup.extension_files(editor, str(program) if program else None)
    assert expected
    for relative, text in expected.items():
        assert (folder / relative).read_text(encoding="utf-8") == text
    if program and editor in ("vscode", "cursor"):
        assert json.dumps(str(program)) in (folder / "package.json").read_text(encoding="utf-8")


@then(parsers.parse('no extension is written for "{editor}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def not_written(ctx: dict[str, Any], editor: str) -> None:
    _run(ctx)
    assert not _editor_folder(ctx, editor).exists()


@then(parsers.parse('the steps name that folder and "{server}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def names(ctx: dict[str, Any], server: str) -> None:
    text = _run(ctx)["text"]
    assert str(_editor_folder(ctx, ctx["pick"])) in text
    assert server in text


@then(parsers.parse('the steps include "{words}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def includes(ctx: dict[str, Any], words: str) -> None:
    assert words in _run(ctx)["text"]
