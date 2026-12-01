"""BDD step definitions for tests/features/core/session.feature."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster import session, store
from ster.core.commands import OwlCreateClass
from ster.edit_target import Ask, Choice
from ster.session_files import SessionFiles, SessionFilesError

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

scenarios("../../features/core/session.feature")

OWL = """\
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix ex: <https://example.org/{ns}#> .
<https://example.org/{ns}#> a owl:Ontology .
ex:Existing a owl:Class ; rdfs:label "Existing"@en .
"""
_FILES, _STEPS, _CHOICE, _ERROR, _LAST = "files", "steps", "choice", "error", "last"
_FOLDER, _TAXONOMY = "folder", "taxonomy"


@pytest.fixture
def ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    steps: list[str] = []
    monkeypatch.setattr(session, "remember", lambda _files: steps.append("remember"))
    return {_FOLDER: tmp_path, _STEPS: steps, _LAST: None, _ERROR: None}


@given(  # noqa: V103  # pytest-bdd reads it
    parsers.parse('a session on "{main}" with "{other}" beside it, read-only')
)
def given_session(ctx, main, other):
    folder = ctx[_FOLDER]
    (folder / main).write_text(OWL.format(ns="gear"), encoding="utf-8")
    (folder / other).write_text(OWL.format(ns="parts"), encoding="utf-8")
    ctx[_TAXONOMY] = store.load(folder / main, context=[folder / other])
    ctx[_FILES] = SessionFiles(folder / main, (folder / other,))


@given(parsers.parse('"{name}" is editable'))  # noqa: V103  # pytest-bdd reads it
def given_editable(ctx, name):
    ctx[_FILES] = ctx[_FILES].unlock(ctx[_FOLDER] / name)


@given(parsers.parse('"{name}" was edited last'))  # noqa: V103  # pytest-bdd reads it
def given_last(ctx, name):
    ctx[_LAST] = ctx[_FOLDER] / name


def _change(ctx, name: str, *, locked: bool) -> None:
    steps = ctx[_STEPS]

    def apply(files: SessionFiles) -> None:
        steps.append("apply")
        ctx[_FILES] = files

    try:
        session.change_lock(
            ctx[_FILES],
            ctx[_FOLDER] / name,
            locked=locked,
            flush=lambda: steps.append("flush"),
            apply=apply,
        )
    except SessionFilesError as error:
        ctx[_ERROR] = str(error)


@when(parsers.parse('"{name}" is unlocked'))  # noqa: V103  # pytest-bdd reads it
def when_unlocked(ctx, name):
    _change(ctx, name, locked=False)


@when(parsers.parse('"{name}" is locked'))  # noqa: V103  # pytest-bdd reads it
def when_locked(ctx, name):
    _change(ctx, name, locked=True)


@when("the taxonomy is made to agree with the roles")  # noqa: V103  # pytest-bdd reads it
def when_agree(ctx):
    session.apply_roles(ctx[_TAXONOMY], ctx[_FILES])


@when(parsers.parse('a new class is placed in the namespace "{ns}"'))  # noqa: V103  # pytest-bdd reads it
def when_placed(ctx, ns):
    uri = f"https://example.org/{ns}#Nut"
    OwlCreateClass(ctx[_FILES].first, uri, None, (("en", "Nut"),)).apply(ctx[_TAXONOMY])
    ctx[_CHOICE] = session.place_new(ctx[_TAXONOMY], ctx[_FILES], uri, ctx[_LAST])


@when(parsers.parse('"{uri}" is recorded in "{name}"'))  # noqa: V103  # pytest-bdd reads it
def when_recorded(ctx, uri, name):
    session.record_placement(ctx[_TAXONOMY], ctx[_FILES], uri, ctx[_FOLDER] / name)


@then(parsers.parse("the steps ran in this order: {order}"))  # noqa: V103  # pytest-bdd reads it
def then_order(ctx, order):
    assert ctx[_STEPS] == order.split(", ")


@then("no step ran")  # noqa: V103  # pytest-bdd reads it
def then_none(ctx):
    assert ctx[_STEPS] == []


@then(parsers.parse('"{name}" is editable'))  # noqa: V103  # pytest-bdd reads it
def then_editable(ctx, name):
    assert ctx[_FILES].unlocked == (ctx[_FOLDER] / name,)


@then(parsers.parse('"{name}" is read-only'))  # noqa: V103  # pytest-bdd reads it
def then_read_only(ctx, name):
    assert ctx[_FILES].unlocked == ()


@then(parsers.parse('the change is refused: "{message}"'))  # noqa: V103  # pytest-bdd reads it
def then_refused(ctx, message):
    assert ctx[_ERROR] == message


@then(parsers.parse('the taxonomy lets "{name}" be edited'))  # noqa: V103  # pytest-bdd reads it
def then_taxonomy_agrees(ctx, name):
    assert ctx[_TAXONOMY].unlocked_files == {ctx[_FOLDER] / name}


@then(parsers.parse('it is saved in "{name}"'))  # noqa: V103  # pytest-bdd reads it
def then_saved(ctx, name):
    assert ctx[_CHOICE] == Choice(ctx[_FOLDER] / name)


@then(parsers.parse('the choice is offered between "{first}" and "{second}"'))  # noqa: V103
def then_offered(ctx, first, second):
    folder = ctx[_FOLDER]
    assert ctx[_CHOICE] == Ask((folder / first, folder / second))


@then(parsers.parse('the taxonomy says "{name}" defines "{uri}"'))  # noqa: V103  # pytest-bdd reads it
def then_defines(ctx, name, uri):
    assert ctx[_TAXONOMY].context_source[uri] == ctx[_FOLDER] / name


@then(parsers.parse('the taxonomy keeps no record for "{uri}"'))  # noqa: V103  # pytest-bdd reads it
def then_no_record(ctx, uri):
    assert uri not in ctx[_TAXONOMY].context_source
