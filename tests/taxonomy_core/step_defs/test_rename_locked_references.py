"""BDD step definitions for tests/features/core/rename_locked_references.feature."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster import store
from ster.core.commands import RenameEntity
from ster.core.service import TaxonomyService
from ster.store.repository import FileRepository
from ster.workspace import TaxonomyWorkspace

scenarios("../../features/core/rename_locked_references.feature")

NS = "https://example.org/"
PREFIXES = f"@prefix ex: <{NS}> .\n@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"


@pytest.fixture
def ctx(tmp_path: Path) -> dict[str, Any]:
    return {"folder": tmp_path, "unlocked": False}


@given(parsers.parse('a gear file defining the class "{name}"'))  # noqa: V103
def gear_file(ctx: dict[str, Any], name: str) -> None:
    ctx["gear"] = ctx["folder"] / "gear.ttl"
    ctx["gear"].write_text(f"{PREFIXES}ex:{name} a owl:Class .\n", encoding="utf-8")


@given(parsers.parse('a places file that says "{who}" is a "{name}"'))  # noqa: V103
def places_file(ctx: dict[str, Any], who: str, name: str) -> None:
    ctx["places"] = ctx["folder"] / "places.ttl"
    ctx["places"].write_text(f"{PREFIXES}ex:{who} a ex:{name} .\n", encoding="utf-8")


@given("the places file is read-only")  # noqa: V103
def places_locked(ctx: dict[str, Any]) -> None:
    ctx["unlocked"] = False


@given("the places file is unlocked")  # noqa: V103
def places_unlocked(ctx: dict[str, Any]) -> None:
    ctx["unlocked"] = True


@when(parsers.parse('"{old}" is renamed "{new}"'))  # noqa: V103
def renamed(ctx: dict[str, Any], old: str, new: str) -> None:
    unlock = [ctx["places"]] if ctx["unlocked"] else []
    taxonomy = store.load(ctx["gear"], context=[ctx["places"]], unlock=unlock)
    repository = FileRepository()
    workspace = TaxonomyWorkspace.from_taxonomy(taxonomy, ctx["gear"])
    service = TaxonomyService(workspace, repository)
    ctx["result"] = service.execute(RenameEntity(ctx["gear"], NS + old, NS + new))


@then(parsers.parse('the rename is refused with "{message}"'))  # noqa: V103
def refused(ctx: dict[str, Any], message: str) -> None:
    assert (ctx["result"].status, ctx["result"].error) == ("failed", message)


@then(parsers.parse('the gear file still defines "{name}"'))  # noqa: V103
def gear_unchanged(ctx: dict[str, Any], name: str) -> None:
    assert f"ex:{name} a owl:Class" in ctx["gear"].read_text(encoding="utf-8")


@then("the rename is accepted")  # noqa: V103
def accepted(ctx: dict[str, Any]) -> None:
    assert ctx["result"].ok


@then(parsers.parse('the places file says "{who}" is a "{name}" once saved'))  # noqa: V103
def places_updated(ctx: dict[str, Any], who: str, name: str) -> None:
    assert f"ex:{who} a ex:{name}" in ctx["places"].read_text(encoding="utf-8")
