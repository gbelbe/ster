"""BDD step definitions for tests/features/core/edit_target.feature."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster.edit_target import (
    ADD_UNDER,
    CREATE,
    EDIT,
    Ask,
    Choice,
    FileFacts,
    Intent,
    Refuse,
    choose_target,
)

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

scenarios("../../features/core/edit_target.feature")

FOLDER = Path("/project")
KIND_OF = {"class": "class", "classes": "class", "property": "property", "properties": "property"}


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {"files": {}, "owners": {}, "last": None}


def _path(name: str) -> Path:
    return FOLDER / name


@given(parsers.parse('two open files "{first}" and "{second}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def two_files(ctx: dict[str, Any], first: str, second: str) -> None:
    ctx["files"] = {name: FileFacts(_path(name)) for name in (first, second)}


@given(parsers.parse('a third open file "{name}" was edited last'))  # noqa: V103  # pytest-bdd step, collected by decorator
def third_file_edited_last(ctx: dict[str, Any], name: str) -> None:
    ctx["files"][name] = FileFacts(_path(name))
    ctx["last"] = _path(name)


@given(parsers.parse('"{uri}" is defined in "{name}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def defined_in(ctx: dict[str, Any], uri: str, name: str) -> None:
    ctx["owners"][uri] = _path(name)


@given(parsers.parse('"{name}" is read-only'))  # noqa: V103  # pytest-bdd step, collected by decorator
def read_only(ctx: dict[str, Any], name: str) -> None:
    ctx["files"][name] = replace(ctx["files"][name], writable=False)


@given(parsers.parse('"{name}" owns the namespace "{namespace}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def owns_namespace(ctx: dict[str, Any], name: str, namespace: str) -> None:
    facts = ctx["files"][name]
    ctx["files"][name] = replace(facts, namespaces=(*facts.namespaces, namespace))


@given(parsers.parse('"{name}" holds {count:d} {kind}'))  # noqa: V103  # pytest-bdd step, collected by decorator
def holds(ctx: dict[str, Any], name: str, count: int, kind: str) -> None:
    singular = KIND_OF[kind]
    facts = ctx["files"][name]
    ctx["files"][name] = replace(facts, counts={**facts.counts, singular: count})


@given(parsers.parse('"{name}" was edited last'))  # noqa: V103  # pytest-bdd step, collected by decorator
def edited_last(ctx: dict[str, Any], name: str) -> None:
    ctx["last"] = _path(name)


def _decide(ctx: dict[str, Any], intent: Intent) -> None:
    ctx["decision"] = choose_target(
        intent, list(ctx["files"].values()), ctx["owners"].get, ctx["last"]
    )


@when(parsers.parse('"{uri}" is edited'))  # noqa: V103  # pytest-bdd step, collected by decorator
def edit(ctx: dict[str, Any], uri: str) -> None:
    _decide(ctx, Intent(EDIT, subject=uri))


@when(parsers.parse('something is added under "{uri}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def add_under(ctx: dict[str, Any], uri: str) -> None:
    _decide(ctx, Intent(ADD_UNDER, subject=uri))


@when(parsers.parse('a {kind} "{uri}" is created'))  # noqa: V103  # pytest-bdd step, collected by decorator
def create(ctx: dict[str, Any], kind: str, uri: str) -> None:
    _decide(ctx, Intent(CREATE, new_uri=uri, entity_kind=kind))


@then(parsers.parse('the edit goes in "{name}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def goes_in(ctx: dict[str, Any], name: str) -> None:
    assert ctx["decision"] == Choice(_path(name))


@then(parsers.parse('the person chooses between "{first}" and "{second}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def person_chooses(ctx: dict[str, Any], first: str, second: str) -> None:
    assert ctx["decision"] == Ask((_path(first), _path(second)))


@then(parsers.parse('the edit is refused because "{name}" is read-only'))  # noqa: V103  # pytest-bdd step, collected by decorator
def refused_read_only(ctx: dict[str, Any], name: str) -> None:
    assert ctx["decision"] == Refuse(f"{name} is read-only, and it defines this.")


@then(parsers.parse('the edit is refused with "{reason}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def refused_with(ctx: dict[str, Any], reason: str) -> None:
    assert ctx["decision"] == Refuse(reason)
