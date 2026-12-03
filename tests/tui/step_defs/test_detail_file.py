"""BDD step definitions for tests/features/tui/detail_file.feature."""

from __future__ import annotations

from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster import store
from ster.tui.app import OntologyApp
from ster.tui.detail import build_sections

pytestmark = pytest.mark.tui  # noqa: V107  # pytest reads it

scenarios("../../features/tui/detail_file.feature")

OWL = """\
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix ex: <https://example.org/{ns}#> .
<https://example.org/{ns}#> a owl:Ontology .
ex:{cls} a owl:Class ; rdfs:label "{cls}"@en .
"""
_TAX, _ROWS, _PARTS = "taxonomy", "rows", "parts"


@pytest.fixture
def ctx(tmp_path: Path) -> dict:
    return {"folder": tmp_path}


@given(  # noqa: V103  # pytest-bdd reads it
    parsers.parse(
        '"gear.ttl" with the class "Wheel", and "parts.ttl" read beside it with the class "Bolt"'
    )
)
def given_files(ctx):
    folder = ctx["folder"]
    (folder / "gear.ttl").write_text(OWL.format(ns="gear", cls="Wheel"), encoding="utf-8")
    (folder / "parts.ttl").write_text(OWL.format(ns=_PARTS, cls="Bolt"), encoding="utf-8")
    ctx[_PARTS] = folder / "parts.ttl"
    ctx[_TAX] = store.load(folder / "gear.ttl", context=[ctx[_PARTS]])


@given(parsers.parse('"parts.ttl" is made editable'))  # noqa: V103  # pytest-bdd reads it
def given_editable(ctx):
    ctx[_TAX].unlocked_files = {ctx[_PARTS]}


@when(parsers.parse('the detail of "{cls}" is built'))  # noqa: V103  # pytest-bdd reads it
def when_built(ctx, cls):
    ns = "gear" if cls == "Wheel" else _PARTS
    sections = build_sections(ctx[_TAX], f"https://example.org/{ns}#{cls}")
    ctx[_ROWS] = [f for section in sections for f in section.fields if f.key == "file"]


@then(parsers.parse('the detail says "{text}"'))  # noqa: V103  # pytest-bdd reads it
def then_says(ctx, text):
    (row,) = ctx[_ROWS]
    assert (row.display, row.value, row.editable) == ("File", text, False)


@then("the detail names no file")  # noqa: V103  # pytest-bdd reads it
def then_none(ctx):
    assert ctx[_ROWS] == []


_ROW = "row"


@when(parsers.parse('the tree row of "{cls}" is built'))  # noqa: V103  # pytest-bdd reads it
def when_row(ctx, cls):
    ns = "gear" if cls == "Wheel" else _PARTS
    app = OntologyApp(ctx[_TAX])
    ctx[_ROW] = app._row_text(f"https://example.org/{ns}#{cls}", "class", cls)


@then(parsers.parse('the row says "{name}" and names no file'))  # noqa: V103  # pytest-bdd reads it
def then_row_plain(ctx, name):
    row = ctx[_ROW]
    assert row.endswith(f" {name}")  # nothing after the name: no file, no lock
    assert ".ttl" not in row


@then(parsers.parse('the row says "{name}" and ends with the lock'))  # noqa: V103  # pytest-bdd reads it
def then_row_locked(ctx, name):
    row = ctx[_ROW]
    assert row.endswith(f" {name} [dim]🔒[/dim]")
    assert ".ttl" not in row
