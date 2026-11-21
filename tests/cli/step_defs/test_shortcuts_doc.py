"""BDD step definitions for tests/features/tui/shortcuts_doc.feature."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import typer.main
from pytest_bdd import parsers, scenarios, then, when

from ster.cli import _app
from ster.nav import shortcuts_doc
from ster.nav.actions import ACTIONS, CLI_COMMANDS, IN_MENU

scenarios("../../features/tui/shortcuts_doc.feature")

ADDED_BY_THE_ROOT = {
    "desktop"
}  # compose.register_desktop adds it; the command line module does not know it
REPO = Path(__file__).resolve().parents[3]


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@when("the shortcuts page is rendered")  # noqa: V103  # pytest-bdd step, collected by decorator
def render_page(ctx: dict[str, Any]) -> None:
    ctx["page"] = shortcuts_doc.render()


@when("the command line's commands are listed")  # noqa: V103  # pytest-bdd step, collected by decorator
def list_commands(ctx: dict[str, Any]) -> None:
    ctx["commands"] = set(typer.main.get_command(_app.app).commands) | ADDED_BY_THE_ROOT


@when("the shortcuts page is written in an empty folder")  # noqa: V103  # pytest-bdd step, collected by decorator
def write_page(ctx: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "docs" / "engineering").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    shortcuts_doc.main()
    ctx["written"] = (tmp_path / shortcuts_doc.PAGE).read_text(encoding="utf-8")
    ctx["page"] = shortcuts_doc.render()


@then("it is the page that is committed")  # noqa: V103  # pytest-bdd step, collected by decorator
def is_committed(ctx: dict[str, Any]) -> None:
    committed = (REPO / shortcuts_doc.PAGE).read_text(encoding="utf-8")
    assert ctx["page"] == committed, "run: uv run python -m ster.nav.shortcuts_doc"


@then(parsers.parse("it has a section for each of {titles}"))  # noqa: V103  # pytest-bdd step, collected by decorator
def has_sections(ctx: dict[str, Any], titles: str) -> None:
    names = [part.strip().strip('"') for part in titles.replace(" and ", ", ").split(",")]
    assert all(f"## {name}\n" in ctx["page"] for name in names)


@then(parsers.parse('it lists the command "{command}" under "{place}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def lists_command(ctx: dict[str, Any], command: str, place: str) -> None:
    assert f"| `{command}` | {place} |" in ctx["page"]


@then("each one has a place in the app or is marked as for scripts")  # noqa: V103  # pytest-bdd step, collected by decorator
def each_has_place(ctx: dict[str, Any]) -> None:
    assert ctx["commands"] == set(CLI_COMMANDS)


@then("each menu entry they name exists in the catalog")  # noqa: V103  # pytest-bdd step, collected by decorator
def entries_exist(ctx: dict[str, Any]) -> None:
    ids = {spec.id for spec in ACTIONS}
    named = {detail for kind, detail in CLI_COMMANDS.values() if kind == IN_MENU}
    assert named <= ids


@then("the file holds the rendered page")  # noqa: V103  # pytest-bdd step, collected by decorator
def file_holds_page(ctx: dict[str, Any]) -> None:
    assert ctx["written"] == ctx["page"]
