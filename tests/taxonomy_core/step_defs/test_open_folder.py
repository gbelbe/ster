"""BDD step definitions for tests/features/core/open_folder.feature."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster.project import Project
from ster.session_files import Role, opening_folder

scenarios("../../features/core/open_folder.feature")

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

_NAMES = re.compile(r'"([^"]+)"')


@pytest.fixture
def ctx(tmp_path: Path) -> dict[str, Any]:
    return {"folder": tmp_path, "metamodel": None, "locked": []}


def _names(text: str) -> list[str]:
    return _NAMES.findall(text)


@given(parsers.parse("a folder holding {listing}"))  # noqa: V103
def a_folder(ctx: dict[str, Any], listing: str) -> None:
    for name in _names(listing):
        path = ctx["folder"] / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")


@given(parsers.parse('"{name}" was chosen as the metamodel'))  # noqa: V103
def metamodel_chosen(ctx: dict[str, Any], name: str) -> None:
    ctx["metamodel"] = ctx["folder"] / name


@given(parsers.parse('"{name}" was locked'))  # noqa: V103
def was_locked(ctx: dict[str, Any], name: str) -> None:
    ctx["locked"].append(ctx["folder"] / name)


@when("the folder is opened")  # noqa: V103
def opened(ctx: dict[str, Any]) -> None:
    ctx["files"] = opening_folder(
        ctx["folder"], include_subfolders=False, metamodel=ctx["metamodel"], locked=ctx["locked"]
    )


@when("the folder is opened with its subfolders")  # noqa: V103
def opened_with_subfolders(ctx: dict[str, Any]) -> None:
    ctx["files"] = opening_folder(ctx["folder"], include_subfolders=True)


@then(parsers.parse("the open files are {listing}, both editable"))  # noqa: V103
def open_and_editable(ctx: dict[str, Any], listing: str) -> None:
    rows = [(path.name, role) for path, role in ctx["files"].rows()]
    assert rows == [(name, Role.EDITABLE) for name in _names(listing)]


@then(parsers.parse("the open files are {listing}"))  # noqa: V103
def open_in_order(ctx: dict[str, Any], listing: str) -> None:
    assert [path.name for path in ctx["files"].paths] == _names(listing)


@then(parsers.parse('"{locked}" is read-only and "{editable}" is editable'))  # noqa: V103
def roles(ctx: dict[str, Any], locked: str, editable: str) -> None:
    files = ctx["files"]
    assert (
        files.role_of(ctx["folder"] / locked),
        files.role_of(ctx["folder"] / editable),
    ) == (Role.READ_ONLY, Role.EDITABLE)


@then("nothing is opened")  # noqa: V103
def nothing(ctx: dict[str, Any]) -> None:
    assert ctx["files"] is None


@when(parsers.parse('"{meta}" is chosen as the metamodel and "{locked}" is locked'))  # noqa: V103
def choices_made(ctx: dict[str, Any], meta: str, locked: str) -> None:
    project = Project(root=ctx["folder"])
    project.remember_metamodel(ctx["folder"] / meta)
    project.remember_locked([ctx["folder"] / locked])
    project.save()


@when("no metamodel is chosen")  # noqa: V103
def no_metamodel(ctx: dict[str, Any]) -> None:
    project = Project(root=ctx["folder"])
    project.remember_metamodel(None)
    project.save()


@then(parsers.parse('a later launch finds "{meta}" as the metamodel and "{locked}" locked'))  # noqa: V103
def later_launch(ctx: dict[str, Any], meta: str, locked: str) -> None:
    project = Project.load(ctx["folder"])
    assert project is not None
    assert project.remembered_metamodel() == ctx["folder"] / meta
    assert project.remembered_locked() == [ctx["folder"] / locked]


@then("a later launch knows the question was answered and finds no metamodel")  # noqa: V103
def later_launch_none(ctx: dict[str, Any]) -> None:
    project = Project.load(ctx["folder"])
    assert project is not None
    assert (project.metamodel_answered, project.remembered_metamodel()) == (True, None)
