"""BDD step definitions for tests/features/tui/shapes_rule_home.feature."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from textual.widgets import Button

from ster import store
from ster.tui.app import OntologyApp
from ster.tui.choice_modal import ChoiceModal

from ..unit.test_tui_app import _action_field, _enforce_field
from ..unit.test_tui_data import DEMO, ZOO

scenarios("../../features/tui/shapes_rule_home.feature")

pytestmark = [pytest.mark.tui, pytest.mark.mutation]  # noqa: V107  # pytest reads it

_NAMES = re.compile(r'"([^"]+)"')
_RULE = f"sh:path <{ZOO}hasOwner>"
_HEADER = "@prefix sh: <http://www.w3.org/ns/shacl#> .\n"


@pytest.fixture
def ctx(tmp_path: Path) -> dict[str, Any]:
    return {"folder": tmp_path, "asked": None}


def _holders(folder: Path) -> list[str]:
    found = sorted(folder.rglob("*.shapes.ttl"))
    return [
        p.relative_to(folder).as_posix() for p in found if _RULE in p.read_text(encoding="utf-8")
    ]


async def _make_mandatory(ctx: dict[str, Any], choose: str | None, remove: bool) -> None:
    folder: Path = ctx["folder"]
    src = folder / ctx["ontology"]
    src.write_text(DEMO.read_text(encoding="utf-8"), encoding="utf-8")
    app = OntologyApp(store.load(src), source=src.name, path=src)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        app._show(ZOO + "hasOwner")
        await pilot.pause()
        app._run_field_action(_enforce_field())
        await pilot.pause()
        if isinstance(app.screen, ChoiceModal):
            ctx["asked"] = [str(b.label).replace("\\", "/") for b in app.screen.query(Button)]
            assert choose is not None
            index = ctx["asked"].index(choose)
            app.screen.query_one(f"#opt-{index}", Button).press()
            await pilot.pause()
        if remove:
            app._run_field_action(_action_field("unenforce_shacl"))
            await pilot.pause()


@given(parsers.parse('an ontology "{name}" and the shapes files {listing}'))  # noqa: V103
def an_ontology_with_shapes(ctx: dict[str, Any], name: str, listing: str) -> None:
    ctx["ontology"] = name
    for shapes in _NAMES.findall(listing):
        path = ctx["folder"] / shapes
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_HEADER, encoding="utf-8")


@when(parsers.parse('the person makes "has owner" mandatory and chooses "{choice}"'))  # noqa: V103
def makes_mandatory_and_chooses(ctx: dict[str, Any], choice: str) -> None:
    asyncio.run(_make_mandatory(ctx, choice, remove=False))


@when(parsers.parse('the person makes "has owner" mandatory and then removes the rule'))  # noqa: V103
def makes_mandatory_then_removes(ctx: dict[str, Any]) -> None:
    asyncio.run(_make_mandatory(ctx, None, remove=True))


@when(parsers.parse('the person makes "has owner" mandatory'))  # noqa: V103
def makes_mandatory(ctx: dict[str, Any]) -> None:
    asyncio.run(_make_mandatory(ctx, None, remove=False))


@then(parsers.parse('the rule is in "{name}" and in no other shapes file'))  # noqa: V103
def rule_only_in(ctx: dict[str, Any], name: str) -> None:
    assert _holders(ctx["folder"]) == [name]


@then(parsers.parse('no shapes file is created beside "{name}"'))  # noqa: V103
def no_sibling(ctx: dict[str, Any], name: str) -> None:
    assert not (ctx["folder"] / name).with_suffix(".shapes.ttl").exists()


@then(parsers.parse('the person was asked to choose between "{first}" and "{second}"'))  # noqa: V103
def was_asked(ctx: dict[str, Any], first: str, second: str) -> None:
    assert ctx["asked"] == [first, second]


@then("no shapes file holds the rule")  # noqa: V103
def nobody_holds_it(ctx: dict[str, Any]) -> None:
    assert _holders(ctx["folder"]) == []


async def _config_round_trip(ctx: dict[str, Any]) -> None:
    from ster.tui.config_modal import EnforceShaclRequested

    folder: Path = ctx["folder"]
    src = folder / ctx["ontology"]
    src.write_text(DEMO.read_text(encoding="utf-8"), encoding="utf-8")
    app = OntologyApp(store.load(src), source=src.name, path=src)
    pred = "http://purl.org/dc/terms/creator"
    team = folder / "team.shapes.ttl"
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        app.on_enforce_shacl_requested(EnforceShaclRequested(pred, "creator", True, "ontology"))
        await pilot.pause()
        ctx["written"] = f"sh:path <{pred}>" in team.read_text(encoding="utf-8")
        app.on_enforce_shacl_requested(EnforceShaclRequested(pred, "creator", False, "ontology"))
        await pilot.pause()
        ctx["removed"] = pred not in team.read_text(encoding="utf-8")


@when("the person makes the ontology's creator mandatory from the config tab and then removes it")  # noqa: V103
def config_round_trip(ctx: dict[str, Any]) -> None:
    asyncio.run(_config_round_trip(ctx))


@then(parsers.parse('the rule was written to "{name}" and later removed'))  # noqa: V103
def written_then_removed(ctx: dict[str, Any], name: str) -> None:
    assert name == "team.shapes.ttl"
    assert ctx["written"] is True and ctx["removed"] is True
