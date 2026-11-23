"""BDD step definitions for tests/features/cli/serve_unlock.feature."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from typer.testing import CliRunner

from ster.session_files import SessionFiles, remember

scenarios("../../features/cli/serve_unlock.feature")

_FOLDER, _CALLS, _RESULT = "folder", "calls", "result"


@pytest.fixture
def ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    monkeypatch.setattr("ster.cli._serve._claim_serve_port", lambda *_a, **_k: None)
    monkeypatch.setattr("ster.cli._serve._warn_about_other_servers", lambda: None)
    monkeypatch.setattr("ster.cli._serve._require_explicit_context", lambda *_a: None)
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        "ster.api_server.serve", lambda file, **options: calls.append({"file": file, **options})
    )
    return {_FOLDER: tmp_path, _CALLS: calls}


def _names(quoted: str) -> list[str]:
    return [
        part.strip().strip('"') for part in quoted.replace(" and ", ", ").split(",") if part.strip()
    ]


@given(parsers.parse("a folder holding {names}"))  # noqa: V103  # pytest-bdd reads it
def given_folder(ctx, names):
    for name in _names(names):
        (ctx[_FOLDER] / name).write_text("@prefix : <https://example.org/o#> .\n", encoding="utf-8")


@given(parsers.parse('"{name}" was unlocked beside "{main}" in the editor'))  # noqa: V103  # pytest-bdd reads it
def given_remembered(ctx, name, main):
    folder = ctx[_FOLDER]
    context = tuple(folder / n for n in ("parts.ttl", "places.ttl"))
    remember(SessionFiles(folder / main, context, (folder / name,)))


def _serve(ctx, main: str, context: list[str], unlock: list[str]) -> None:
    from ster.cli import app

    folder = ctx[_FOLDER]
    args = ["serve", str(folder / main)]
    for name in context:
        args += ["--context-files", str(folder / name)]
    for name in unlock:
        args += ["--unlock", str(folder / name)]
    ctx[_RESULT] = CliRunner().invoke(app, args)


@when(  # noqa: V103  # pytest-bdd reads it
    parsers.re(
        r'ster serve is run on "(?P<main>[^"]+)" with "(?P<a>[^"]+)" and "(?P<b>[^"]+)" as context'
    )
)
def when_serve(ctx, main, a, b):
    _serve(ctx, main, [a, b], [])


@when(  # noqa: V103  # pytest-bdd reads it
    parsers.parse(
        'ster serve is run on "{main}" with "{a}" and "{b}" as context, unlocking "{name}"'
    )
)
def when_serve_unlocking(ctx, main, a, b, name):
    _serve(ctx, main, [a, b], [name])


@when(  # noqa: V103  # pytest-bdd reads it
    parsers.re(
        r'ster serve is run on "(?P<main>[^"]+)" with "(?P<a>[^"]+)" as context, unlocking "(?P<name>[^"]+)"'
    )
)
def when_serve_stray(ctx, main, a, name):
    _serve(ctx, main, [a], [name])


def _started_with(ctx) -> dict[str, Any]:
    assert ctx[_RESULT].exit_code == 0, ctx[_RESULT].output
    (call,) = ctx[_CALLS]
    return call


@then(  # noqa: V103  # pytest-bdd reads it
    parsers.parse('the server is started with "{a}" and "{b}" as context, and nothing unlocked')
)
def then_nothing_unlocked(ctx, a, b):
    call = _started_with(ctx)
    folder = ctx[_FOLDER].resolve()
    assert (call["context"], call["unlock"]) == ([folder / a, folder / b], [])


@then(  # noqa: V103  # pytest-bdd reads it
    parsers.parse('the server is started with "{a}" and "{b}" as context, and "{name}" unlocked')
)
def then_unlocked(ctx, a, b, name):
    call = _started_with(ctx)
    folder = ctx[_FOLDER].resolve()
    assert (call["context"], call["unlock"]) == ([folder / a, folder / b], [folder / name])


@then(  # noqa: V103  # pytest-bdd reads it
    parsers.parse('the command is refused saying "{name}" is not among the context files')
)
def then_refused(ctx, name):
    assert ctx[_RESULT].exit_code != 0
    said = " ".join(ctx[_RESULT].output.replace("│", " ").replace("\n", "").split())
    assert "which is not among the --context-files" in said.replace("- ", "-")
    assert name in said.replace(" ", "")
    assert ctx[_CALLS] == []
