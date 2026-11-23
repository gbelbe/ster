"""BDD step definitions for tests/features/core/session_files.feature."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster.session_files import Role, SessionFiles, SessionFilesError, recalled, remember

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

scenarios("../../features/core/session_files.feature")


@pytest.fixture
def ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    monkeypatch.chdir(tmp_path)
    return {"folder": tmp_path, "error": None}


def _names(quoted: str) -> list[str]:
    return [
        part.strip().strip('"') for part in quoted.replace(" and ", ", ").split(",") if part.strip()
    ]


@given(  # noqa: V103  # pytest-bdd reads it
    parsers.parse('a session on "{main}" with "{first}" and "{second}" beside it')
)
def given_session(ctx, main, first, second):
    for name in (main, first, second):
        (ctx["folder"] / name).write_text("x")
    folder = ctx["folder"]
    ctx["files"] = SessionFiles(folder / main, (folder / first, folder / second))


def _change(ctx, action, name) -> None:
    try:
        ctx["files"] = action(ctx["files"], ctx["folder"] / name)
    except SessionFilesError as error:
        ctx["error"] = str(error)


@given(parsers.parse('"{name}" is unlocked'))  # noqa: V103  # pytest-bdd reads it
@when(parsers.parse('"{name}" is unlocked'))  # noqa: V103  # pytest-bdd reads it
def unlocked(ctx, name):
    _change(ctx, SessionFiles.unlock, name)


@when(parsers.parse('"{name}" is locked'))  # noqa: V103  # pytest-bdd reads it
def locked(ctx, name):
    _change(ctx, SessionFiles.lock, name)


@when(parsers.parse('"{name}" is made the main file'))  # noqa: V103  # pytest-bdd reads it
def made_main(ctx, name):
    _change(ctx, SessionFiles.make_main, name)


@given("the choice is remembered")  # noqa: V103  # pytest-bdd reads it
def given_remembered(ctx):
    remember(ctx["files"])


@when("the choice is remembered and recalled")  # noqa: V103  # pytest-bdd reads it
def when_remembered_and_recalled(ctx):
    remember(ctx["files"])
    ctx["files"] = recalled(ctx["files"].main)


@when(parsers.parse('"{name}" is deleted and the choice is recalled'))  # noqa: V103  # pytest-bdd reads it
def when_deleted_and_recalled(ctx, name):
    (ctx["folder"] / name).unlink()
    ctx["files"] = recalled(ctx["files"].main)


@when("the choice is recalled without having been remembered")  # noqa: V103  # pytest-bdd reads it
def when_recalled_unremembered(ctx):
    ctx["files"] = recalled(ctx["files"].main)


def _roles(ctx) -> dict[str, str]:
    return {path.name: str(role) for path, role in ctx["files"].rows()}


@then(  # noqa: V103  # pytest-bdd reads it
    parsers.re(r'(?P<listing>(?:"[^"]+" is (?:main|editable|read-only)(?:, | and )?)+)')
)
def then_roles(ctx, listing):
    said = re.findall(r'"([^"]+)" is (main|editable|read-only)', listing)
    assert _roles(ctx) == dict(said)


@then(parsers.parse('"{name}" is read-only again'))  # noqa: V103  # pytest-bdd reads it
def then_read_only(ctx, name):
    assert ctx["files"].role_of(ctx["folder"] / name) is Role.READ_ONLY


@then(parsers.parse('"{first}" and "{second}" are editable, in that order'))  # noqa: V103  # pytest-bdd reads it
def then_order(ctx, first, second):
    folder = ctx["folder"]
    assert ctx["files"].unlocked == (folder / first, folder / second)


@then(parsers.parse('the change is refused: "{message}"'))  # noqa: V103  # pytest-bdd reads it
def then_refused(ctx, message):
    assert ctx["error"] == message


@then(parsers.parse("the files are listed as {listing}"))  # noqa: V103  # pytest-bdd reads it
def then_listed(ctx, listing):
    expected = [tuple(part.replace('"', "").split()) for part in listing.split(", ")]
    assert [(path.name, str(role)) for path, role in ctx["files"].rows()] == expected


@then(parsers.parse('"{name}" is the only file beside "{main}", and it is read-only'))  # noqa: V103  # pytest-bdd reads it
def then_only_beside(ctx, name, main):
    folder = ctx["folder"]
    assert ctx["files"] == SessionFiles(folder / main, (folder / name,))


@then(parsers.parse('"{main}" is the only open file'))  # noqa: V103  # pytest-bdd reads it
def then_alone(ctx, main):
    assert ctx["files"] == SessionFiles(ctx["folder"] / main)
