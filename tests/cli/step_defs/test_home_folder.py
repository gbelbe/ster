"""BDD step definitions for tests/features/cli/home_folder.feature."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster.cli import _constants, _home
from ster.project import Project

scenarios("../../features/cli/home_folder.feature")

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

_NAMES = re.compile(r'"([^"]+)"')


@pytest.fixture
def ctx(tmp_path: Path, monkeypatch) -> dict[str, Any]:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(_home, "_print_home_intro", lambda: None)
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    return {"folder": tmp_path}


@given(parsers.parse("a folder holding {listing}"))  # noqa: V103
def a_folder(ctx: dict[str, Any], listing: str) -> None:
    for name in _NAMES.findall(listing):
        path = ctx["folder"] / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")


@given("a folder holding no RDF file")  # noqa: V103
def an_empty_folder(ctx: dict[str, Any]) -> None:
    (ctx["folder"] / "notes.md").write_text("x", encoding="utf-8")


@when("the home screen looks at the folder")  # noqa: V103
def looks(ctx: dict[str, Any]) -> None:
    ctx["found"] = _home._found_taxonomy_files()


def _take_first_entry(ctx: dict[str, Any]) -> tuple[Path | None, Any]:
    found = _home._found_taxonomy_files()
    ctx["found"] = found
    with patch("ster.ask.text", return_value="1"):
        return _home._home_obtain_action(None, None, found)


@when("the home menu is shown and the person takes the first entry")  # noqa: V103
def takes_first(ctx: dict[str, Any]) -> None:
    ctx["chosen"], _ = _take_first_entry(ctx)


@when("the home menu is shown and the person takes the first entry and opens it")  # noqa: V103
def takes_first_and_opens(ctx: dict[str, Any]) -> None:
    chosen, action = _take_first_entry(ctx)
    with patch.object(_home._viewer, "_open_viewer_choosing") as choosing:
        _home._home_perform(action, chosen, ctx["found"], None)
    ctx["choosing"] = choosing


@then(parsers.parse("it found {listing}"))  # noqa: V103
def found(ctx: dict[str, Any], listing: str) -> None:
    assert ctx["found"] == [ctx["folder"] / name for name in _NAMES.findall(listing)]


@then("the folder was chosen")  # noqa: V103
def folder_chosen(ctx: dict[str, Any]) -> None:
    assert ctx["chosen"] == _constants._FOLDER_SENTINEL


@then("the demo was chosen")  # noqa: V103
def demo_chosen(ctx: dict[str, Any]) -> None:
    """The demo is written into the folder and handed back as the file to open."""
    chosen = ctx["chosen"]
    assert chosen is not None and chosen.parent == ctx["folder"]
    assert chosen.read_text(encoding="utf-8") == _constants._DEMO_FILE.read_text(encoding="utf-8")


@then("the editor was opened to choose among the files of the folder")  # noqa: V103
def editor_opened(ctx: dict[str, Any]) -> None:
    ctx["choosing"].assert_called_once_with("en")


def _menu_choice(ctx: dict[str, Any], typed: str) -> Path | None:
    found = _home._found_taxonomy_files()
    ctx["found"] = found
    with patch("ster.ask.text", return_value=typed):
        return _home._home_obtain_action(None, None, found)[0]


@when(parsers.parse('the home menu is shown and the person types "{typed}"'))  # noqa: V103
def types_something(ctx: dict[str, Any], typed: str) -> None:
    ctx["chosen"] = _menu_choice(ctx, typed)


def _run_action(ctx: dict[str, Any], selected: Path) -> None:
    ctx["found"] = _home._found_taxonomy_files()
    with patch.object(
        _home._query_launcher, "_dispatch_menu_action", return_value=True
    ) as dispatch:
        _home._home_perform(_constants._GRAPH_SENTINEL, selected, ctx["found"], None)
    ctx["dispatch"] = dispatch


@when("the person chooses the graph action on the folder")  # noqa: V103
def graph_on_folder(ctx: dict[str, Any]) -> None:
    _run_action(ctx, _constants._FOLDER_SENTINEL)


@when(parsers.parse('the person chooses the graph action on the file "{name}"'))  # noqa: V103
def graph_on_file(ctx: dict[str, Any], name: str) -> None:
    _run_action(ctx, ctx["folder"] / name)


@then(parsers.parse("the action was given {listing}"))  # noqa: V103
def action_given(ctx: dict[str, Any], listing: str) -> None:
    ctx["dispatch"].assert_called_once_with(
        _constants._GRAPH_SENTINEL, [ctx["folder"] / name for name in _NAMES.findall(listing)]
    )


@given(parsers.parse('the project remembers the language "{lang}" and the metamodel "{metamodel}"'))  # noqa: V103
def project_remembers(ctx: dict[str, Any], lang: str, metamodel: str) -> None:
    Project(root=ctx["folder"], lang=lang, metamodel=metamodel, metamodel_answered=True).save()


@when(parsers.parse('the person opens the file "{name}" in the editor'))  # noqa: V103
def opens_file(ctx: dict[str, Any], name: str) -> None:
    file = ctx["folder"] / name
    with (
        patch.object(_home._workspace_ui, "_load_workspace"),
        patch.object(_home._workspace_ui, "context_files_for", return_value=[]),
        patch.object(_home._viewer, "_open_viewer"),
        patch.object(_home._file_picker, "_save_session"),
    ):
        _home._open_selected_in_viewer([file], [file], Project.load(ctx["folder"]))


@then(parsers.parse('the project still remembers the language "{lang}" and the metamodel "{mm}"'))  # noqa: V103
def project_still_remembers(ctx: dict[str, Any], lang: str, mm: str) -> None:
    kept = Project.load(ctx["folder"])
    assert kept is not None
    assert (kept.lang, kept.metamodel, kept.metamodel_answered) == (lang, mm, True)


@when(parsers.parse('the editor fails to start on the folder with "{why}"'))  # noqa: V103
def editor_fails(ctx: dict[str, Any], why: str) -> None:
    ctx["errors"] = []
    with (
        patch.object(_home._viewer, "_open_viewer_choosing", side_effect=RuntimeError(why)),
        patch.object(_home._app.err, "print", side_effect=lambda text: ctx["errors"].append(text)),
    ):
        _home._open_folder_in_viewer(None)


@then(parsers.parse('the person is told "{message}"'))  # noqa: V103
def told(ctx: dict[str, Any], message: str) -> None:
    assert ctx["errors"] == [f"[red]{message}[/red]"]


@when("the folder's action menu is shown without a terminal")  # noqa: V103
def folder_menu(ctx: dict[str, Any]) -> None:
    from ster.cli import _file_picker, _workspace_ui

    printed: list[str] = []

    def record(*args: object, **_kwargs: object) -> None:
        printed.append(str(args[0]) if args else "")

    with (
        patch.object(_workspace_ui.console, "print", side_effect=record),
        patch("ster.ask.text", return_value="1"),
    ):
        _workspace_ui._home_menu_fallback(
            _constants._FOLDER_SENTINEL, _workspace_ui._home_actions()
        )
    ctx["printed"] = printed
    ctx["label"] = _file_picker._picker_item_label([_constants._FOLDER_SENTINEL], 0, False, None)


@then("the menu names the folder and offers the folder entry in the file picker")  # noqa: V103
def menu_names_folder(ctx: dict[str, Any]) -> None:
    assert any(f"{ctx['folder'].name}/" in line for line in ctx["printed"])
    assert "Open this folder" in ctx["label"]


@when(parsers.parse('the person opens the file "{name}" from the home menu'))  # noqa: V103
def opens_from_menu(ctx: dict[str, Any], name: str) -> None:
    file = ctx["folder"] / name
    ctx["found"] = _home._found_taxonomy_files()
    with (
        patch.object(_home._query_launcher, "_dispatch_menu_action", return_value=False),
        patch.object(_home, "_open_selected_in_viewer") as opener,
    ):
        _home._home_perform([file], file, ctx["found"], None)
    ctx["opener"] = opener


@then(parsers.parse('the editor was given "{name}"'))  # noqa: V103
def editor_given(ctx: dict[str, Any], name: str) -> None:
    ctx["opener"].assert_called_once_with([ctx["folder"] / name], ctx["found"], None)


def _open_with_failure(ctx: dict[str, Any], name: str, **failing: Exception) -> None:
    file = ctx["folder"] / name
    ctx["errors"] = []
    with (
        patch.object(_home._workspace_ui, "context_files_for", return_value=[]),
        patch.object(_home._file_picker, "_save_session"),
        patch.object(_home._app.err, "print", side_effect=lambda text: ctx["errors"].append(text)),
        patch.object(_home._workspace_ui, "_load_workspace", side_effect=failing.get("workspace")),
        patch.object(_home._viewer, "_open_viewer", side_effect=failing.get("viewer")),
    ):
        _home._open_selected_in_viewer([file], [file], None)


@when(parsers.parse('the file "{name}" is opened but its workspace cannot be loaded with "{why}"'))  # noqa: V103
def workspace_fails(ctx: dict[str, Any], name: str, why: str) -> None:
    _open_with_failure(ctx, name, workspace=RuntimeError(why))


@when(parsers.parse('the file "{name}" is opened but the editor fails with "{why}"'))  # noqa: V103
def single_editor_fails(ctx: dict[str, Any], name: str, why: str) -> None:
    _open_with_failure(ctx, name, viewer=RuntimeError(why))
