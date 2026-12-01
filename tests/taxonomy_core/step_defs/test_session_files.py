"""BDD step definitions for tests/features/core/session_files.feature."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster.session_files import (
    Role,
    SessionFiles,
    SessionFilesError,
    opening,
    recalled,
    remember,
)

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

scenarios("../../features/core/session_files.feature")

_FOLDER, _PLACES, _FILES = "folder", "places.ttl", "files"


@pytest.fixture
def ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    monkeypatch.chdir(tmp_path)
    return {_FOLDER: tmp_path, "error": None}


def _names(quoted: str) -> list[str]:
    return [
        part.strip().strip('"') for part in quoted.replace(" and ", ", ").split(",") if part.strip()
    ]


@given(  # noqa: V103  # pytest-bdd reads it
    parsers.parse('a session on "{main}" with "{first}" and "{second}" beside it')
)
def given_session(ctx, main, first, second):
    for name in (main, first, second):
        (ctx[_FOLDER] / name).write_text("x")
    folder = ctx[_FOLDER]
    ctx[_FILES] = SessionFiles(folder / main, (folder / first, folder / second))


def _change(ctx, action, name) -> None:
    try:
        ctx[_FILES] = action(ctx[_FILES], ctx[_FOLDER] / name)
    except SessionFilesError as error:
        ctx["error"] = str(error)


@given(parsers.parse('"{name}" is unlocked'))  # noqa: V103  # pytest-bdd reads it
@when(parsers.parse('"{name}" is unlocked'))  # noqa: V103  # pytest-bdd reads it
def unlocked(ctx, name):
    _change(ctx, SessionFiles.unlock, name)


@when(parsers.parse('"{name}" is locked'))  # noqa: V103  # pytest-bdd reads it
def locked(ctx, name):
    _change(ctx, SessionFiles.lock, name)


@given("the choice is remembered")  # noqa: V103  # pytest-bdd reads it
def given_remembered(ctx):
    remember(ctx[_FILES])


@when("the choice is remembered and recalled")  # noqa: V103  # pytest-bdd reads it
def when_remembered_and_recalled(ctx):
    remember(ctx[_FILES])
    ctx[_FILES] = recalled(ctx[_FILES].first)


@when(parsers.parse('"{name}" is deleted and the choice is recalled'))  # noqa: V103  # pytest-bdd reads it
def when_deleted_and_recalled(ctx, name):
    (ctx[_FOLDER] / name).unlink()
    ctx[_FILES] = recalled(ctx[_FILES].first)


@when("the choice is recalled without having been remembered")  # noqa: V103  # pytest-bdd reads it
def when_recalled_unremembered(ctx):
    ctx[_FILES] = recalled(ctx[_FILES].first)


def _roles(ctx) -> dict[str, str]:
    return {path.name: str(role) for path, role in ctx[_FILES].rows()}


@then(  # noqa: V103  # pytest-bdd reads it
    parsers.re(r'(?P<listing>(?:"[^"]+" is (?:main|editable|read-only)(?:, | and )?)+)')
)
def then_roles(ctx, listing):
    said = re.findall(r'"([^"]+)" is (main|editable|read-only)', listing)
    assert _roles(ctx) == dict(said)


@then(parsers.parse('"{name}" is read-only again'))  # noqa: V103  # pytest-bdd reads it
def then_read_only(ctx, name):
    assert ctx[_FILES].role_of(ctx[_FOLDER] / name) is Role.READ_ONLY


@then(parsers.parse('"{first}" and "{second}" are editable, in that order'))  # noqa: V103  # pytest-bdd reads it
def then_order(ctx, first, second):
    folder = ctx[_FOLDER]
    assert ctx[_FILES].unlocked == (folder / first, folder / second)


@then(parsers.parse('the change is refused: "{message}"'))  # noqa: V103  # pytest-bdd reads it
def then_refused(ctx, message):
    assert ctx["error"] == message


@then(parsers.parse("the files are listed as {listing}"))  # noqa: V103  # pytest-bdd reads it
def then_listed(ctx, listing):
    expected = [tuple(part.replace('"', "").split()) for part in listing.split(", ")]
    assert [(path.name, str(role)) for path, role in ctx[_FILES].rows()] == expected


@then(parsers.parse('"{name}" is the only file beside "{main}", and it is read-only'))  # noqa: V103  # pytest-bdd reads it
def then_only_beside(ctx, name, main):
    folder = ctx[_FOLDER]
    assert ctx[_FILES] == SessionFiles(folder / main, (folder / name,))


@then(parsers.parse('"{main}" is the only open file'))  # noqa: V103  # pytest-bdd reads it
def then_alone(ctx, main):
    assert ctx[_FILES] == SessionFiles(ctx[_FOLDER] / main)


def _open(ctx, unlock) -> None:
    folder = ctx[_FOLDER]
    (folder / _PLACES).write_text("x")
    ctx[_FILES] = opening(folder / "gear.ttl", [folder / "parts.ttl", folder / _PLACES], unlock)


@when(  # noqa: V103  # pytest-bdd reads it
    parsers.parse(
        'the files are opened with "parts.ttl" and "places.ttl" beside "gear.ttl" and no unlock given'
    )
)
def when_opened_plain(ctx):
    _open(ctx, None)


@when(  # noqa: V103  # pytest-bdd reads it
    parsers.parse(
        'the files are opened with "parts.ttl" and "places.ttl" beside "gear.ttl" and "{name}" unlocked'
    )
)
def when_opened_unlocking(ctx, name):
    _open(ctx, [ctx[_FOLDER] / name])


@when(  # noqa: V103  # pytest-bdd reads it
    parsers.parse(
        'the files are opened with "parts.ttl" and "places.ttl" beside "gear.ttl" and nothing unlocked'
    )
)
def when_opened_locked(ctx):
    _open(ctx, [])


@then(  # noqa: V103  # pytest-bdd reads it
    parsers.re(
        r'beside "gear.ttl", "parts.ttl" is (?P<first>editable|read-only) and "places.ttl" is (?P<second>editable|read-only)'
    )
)
def then_beside(ctx, first, second):
    roles = {path.name: str(role) for path, role in ctx[_FILES].rows()}
    assert (roles["parts.ttl"], roles[_PLACES]) == (first, second)


@given(  # noqa: V103  # pytest-bdd reads it
    parsers.parse(
        'a project file from an older ster that read "{one}" and "{two}" beside "{first}", with "{unlocked}" unlocked'
    )
)
def given_older_project_file(ctx, one, two, first, unlocked):
    folder = ctx[_FOLDER]
    for name in (first, one, two):
        (folder / name).write_text("x")
    older = {"files": [], "context": {first: [one, two]}, "unlocked": {first: [unlocked]}}
    (folder / ".ster").mkdir()
    (folder / ".ster" / "project.json").write_text(json.dumps(older))


@given(parsers.parse('"{first}" with "{other}" beside it is remembered'))  # noqa: V103  # pytest-bdd reads it
def given_remembered_beside(ctx, first, other):
    folder = ctx[_FOLDER]
    (folder / _PLACES).write_text("x")
    for name in (first, other):
        (folder / name).write_text("x")
    remember(SessionFiles(folder / first, (folder / other,)))


@when(parsers.parse('"{name}" is opened again'))  # noqa: V103  # pytest-bdd reads it
def when_opened_again(ctx, name):
    ctx[_FILES] = recalled(ctx[_FOLDER] / name)
