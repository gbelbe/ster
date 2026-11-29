"""BDD step definitions for tests/features/cli/folder_argument.feature."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from typer.testing import CliRunner

from ster.project import Project
from tests.support.serve_recorder import names_in, record_serve_calls

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

scenarios("../../features/cli/folder_argument.feature")

_FOLDER, _CALLS, _RESULT = "folder", "calls", "result"
_RDF = "@prefix : <https://example.org/o#> .\n"


@pytest.fixture
def ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    calls = record_serve_calls(monkeypatch)

    def open_viewer(file: Path, *_lang: object, context: list[Path] | None = None) -> None:
        calls.append({"file": file, "context": context})

    monkeypatch.setattr("ster.cli._viewer._open_viewer", open_viewer)
    return {_FOLDER: tmp_path, _CALLS: calls}


@given(parsers.parse("a folder holding {names}"))  # noqa: V103  # pytest-bdd reads it
def given_folder(ctx, names):
    for name in names_in(names):
        path = ctx[_FOLDER] / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_RDF, encoding="utf-8")


@given("an empty folder")  # noqa: V103  # pytest-bdd reads it
def given_empty(ctx):
    for path in ctx[_FOLDER].rglob("*.ttl"):
        path.unlink()


def _project(ctx) -> Project:
    return Project.load(ctx[_FOLDER]) or Project(root=ctx[_FOLDER])


@given(parsers.parse('"{name}" was locked in the project'))  # noqa: V103  # pytest-bdd reads it
def given_locked(ctx, name):
    project = _project(ctx)
    project.remember_locked([ctx[_FOLDER] / name])
    project.save()


@given(parsers.parse('"{name}" is the project\'s metamodel'))  # noqa: V103  # pytest-bdd reads it
def given_metamodel(ctx, name):
    project = _project(ctx)
    project.remember_metamodel(ctx[_FOLDER] / name)
    project.save()


def _run(ctx, *args: str) -> None:
    from ster.cli import app

    ctx[_RESULT] = CliRunner().invoke(app, [*args, str(ctx[_FOLDER])])


@when("ster serve is run on the folder")  # noqa: V103  # pytest-bdd reads it
def when_serve(ctx):
    _run(ctx, "serve")


@when("ster show is run on the folder")  # noqa: V103  # pytest-bdd reads it
def when_show(ctx):
    _run(ctx, "show")


@when(parsers.parse('ster serve is run on the folder with "{name}" as context'))  # noqa: V103  # pytest-bdd reads it
def when_serve_with_context(ctx, name):
    from ster.cli import app

    args = ["serve", str(ctx[_FOLDER]), "--context-files", str(ctx[_FOLDER] / name)]
    ctx[_RESULT] = CliRunner().invoke(app, args)


def _call(ctx) -> dict[str, Any]:
    assert ctx[_RESULT].exit_code == 0, ctx[_RESULT].output
    (call,) = ctx[_CALLS]
    return call


def _paths(ctx, names: str) -> list[Path]:
    return [ctx[_FOLDER].resolve() / name for name in names_in(names)]


@then(  # noqa: V103  # pytest-bdd reads it
    parsers.parse('the server is started on "{main}" with {beside} beside it, all unlocked')
)
def then_all_unlocked(ctx, main, beside):
    call = _call(ctx)
    context = _paths(ctx, beside)
    assert (call["file"], call["context"], call["unlock"]) == (
        ctx[_FOLDER].resolve() / main,
        context,
        context,
    )


@then(  # noqa: V103  # pytest-bdd reads it
    parsers.parse(
        'the server is started on "{main}" with {beside} beside it, "{unlocked}" unlocked'
    )
)
def then_some_unlocked(ctx, main, beside, unlocked):
    call = _call(ctx)
    assert (call["file"], call["context"], call["unlock"]) == (
        ctx[_FOLDER].resolve() / main,
        _paths(ctx, beside),
        _paths(ctx, f'"{unlocked}"'),
    )


@then(  # noqa: V103  # pytest-bdd reads it
    parsers.parse('the editor is opened on "{main}" with {beside} beside it')
)
def then_editor(ctx, main, beside):
    call = _call(ctx)
    assert (call["file"], call["context"]) == (
        ctx[_FOLDER].resolve() / main,
        _paths(ctx, beside),
    )


def _said(ctx) -> str:
    return " ".join(ctx[_RESULT].output.replace("│", " ").replace("\n", " ").split())


@then("the command is refused saying there is no RDF file under it")  # noqa: V103  # pytest-bdd reads it
def then_none(ctx):
    assert ctx[_RESULT].exit_code != 0
    assert "no RDF file under" in _said(ctx)
    assert ctx[_CALLS] == []


@then("the command is refused saying a folder opens every file under it")  # noqa: V103  # pytest-bdd reads it
def then_context(ctx):
    assert ctx[_RESULT].exit_code != 0
    assert "opens every RDF file under it" in _said(ctx)
    assert ctx[_CALLS] == []


@when("the graph view is opened on the files of the folder")  # noqa: V103  # pytest-bdd reads it
def when_graph(ctx, monkeypatch):
    from unittest.mock import patch

    from ster.cli import _run_graph_viz_interactive
    from ster.rdf_files import rdf_files_under

    drawn: list[Any] = []
    with (
        patch("ster.viz_vowl.open_in_browser", side_effect=lambda t, f, *_a: drawn.append((t, f))),
        patch("ster.cli._export._free_graph_port", return_value=True),
    ):
        _run_graph_viz_interactive(rdf_files_under(ctx[_FOLDER]))
    ctx["drawn"] = drawn


@then(  # noqa: V103  # pytest-bdd reads it
    parsers.parse('the graph is drawn from "{main}" with {beside} beside it')
)
def then_drawn(ctx, main, beside):
    ((taxonomy, file),) = ctx["drawn"]
    assert file == ctx[_FOLDER] / main
    assert taxonomy.context_files == [ctx[_FOLDER] / n for n in names_in(beside)]
