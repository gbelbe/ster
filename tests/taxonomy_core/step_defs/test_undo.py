"""BDD step definitions for tests/features/core/undo.feature.

A real TaxonomyService over real files (gear.ttl, and parts.ttl read beside it and editable), so every step
runs the whole pipeline: apply, save, swap, history, and the multi-file save's baselines.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster import store
from ster.core.commands import OwlSetLabel, RenameEntity
from ster.core.service import TaxonomyService

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

scenarios("../../features/core/undo.feature")

OWL = """\
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix ex: <https://example.org/{ns}#> .
<https://example.org/{ns}#> a owl:Ontology .
ex:{cls} a owl:Class ; rdfs:label "{cls}"@en .
"""
_PARTS_FILE = "parts.ttl"
_GEAR_NS, _PARTS_NS = "gear", "parts"
_NS = {"Wheel": _GEAR_NS, "Tyre": _GEAR_NS, "Bolt": _PARTS_NS}
_SVC, _GEAR, _PARTS, _RESULT, _RENAMES = "svc", "gear", "parts", "result", "renames"
_FOLDER = "folder"


@dataclass
class _Workspace:
    taxonomies: dict = field(default_factory=dict)


class _Persistence:
    def save(self, taxonomy: Any, path: Path) -> None:
        store.save(taxonomy, path)


def _uri(name: str) -> str:
    return f"https://example.org/{_NS[name]}#{name}"


@pytest.fixture
def ctx(tmp_path: Path) -> dict[str, Any]:
    return {_FOLDER: tmp_path, _RESULT: None, _RENAMES: []}


@given(  # noqa: V103  # pytest-bdd reads it
    parsers.parse(
        '"gear.ttl" with the class "Wheel", and "parts.ttl" read beside it and editable with the class "Bolt"'
    )
)
def given_files(ctx):
    folder = ctx[_FOLDER]
    gear, parts = folder / "gear.ttl", folder / _PARTS_FILE
    gear.write_text(OWL.format(ns=_GEAR_NS, cls="Wheel"), encoding="utf-8")
    parts.write_text(OWL.format(ns=_PARTS_NS, cls="Bolt"), encoding="utf-8")
    workspace = _Workspace({gear: store.load(gear, context=[parts], unlock=[parts])})
    service = TaxonomyService(workspace, _Persistence())
    service.add_rename_listener(lambda path, renamed: ctx[_RENAMES].append((path, renamed)))
    ctx.update({_GEAR: gear, _PARTS: parts, _SVC: service, "workspace": workspace})


def _live(ctx):
    return ctx["workspace"].taxonomies[ctx[_GEAR]]


@when(parsers.parse('the label of "{name}" is set to "{value}"'))  # noqa: V103  # pytest-bdd reads it
def when_labelled(ctx, name, value):
    ctx[_RESULT] = ctx[_SVC].execute(OwlSetLabel(ctx[_GEAR], _uri(name), "en", value))
    assert ctx[_RESULT].ok, ctx[_RESULT].error


@when(parsers.parse('"{old}" is renamed to "{new}"'))  # noqa: V103  # pytest-bdd reads it
def when_renamed(ctx, old, new):
    ctx[_RESULT] = ctx[_SVC].execute(RenameEntity(ctx[_GEAR], _uri(old), _uri(new)))
    assert ctx[_RESULT].ok, ctx[_RESULT].error


@when("the last change is undone")  # noqa: V103  # pytest-bdd reads it
def when_undone(ctx):
    ctx[_RESULT] = ctx[_SVC].undo(ctx[_GEAR])


@when("the last change is redone")  # noqa: V103  # pytest-bdd reads it
def when_redone(ctx):
    ctx[_RESULT] = ctx[_SVC].redo(ctx[_GEAR])


@when(parsers.parse("the last change is undone based on version {version:d}"))  # noqa: V103
def when_undone_stale(ctx, version):
    ctx[_RESULT] = ctx[_SVC].undo(ctx[_GEAR], base_version=version)


@when(parsers.parse('"{name}" is locked'))  # noqa: V103  # pytest-bdd reads it
def when_locked(ctx, name):
    _live(ctx).unlocked_files = set()


@when("the history is cleared")  # noqa: V103  # pytest-bdd reads it
def when_cleared(ctx):
    ctx[_SVC].clear_history(ctx[_GEAR])


def _label(taxonomy: Any, name: str) -> str:
    (label,) = [x.value for x in taxonomy.owl_classes[_uri(name)].labels if x.lang == "en"]
    return label


@then(  # noqa: V103  # pytest-bdd reads it
    parsers.parse('the label of "{name}" is "{value}" in the model and in "{file}"')
)
def then_label(ctx, name, value, file):
    in_file = store.load(ctx[_FOLDER] / file)
    assert _label(_live(ctx), name) == value
    assert _label(in_file, name) == value


@then("there is nothing to redo")  # noqa: V103  # pytest-bdd reads it
def then_no_redo(ctx):
    assert ctx[_SVC].history(ctx[_GEAR])[1] == []


@then("there is nothing to undo")  # noqa: V103  # pytest-bdd reads it
def then_no_undo(ctx):
    assert ctx[_SVC].history(ctx[_GEAR])[0] == []


@then(parsers.parse("the version is {version:d}"))  # noqa: V103  # pytest-bdd reads it
def then_version(ctx, version):
    assert ctx[_SVC].version(ctx[_GEAR]) == version
    assert ctx[_RESULT].version == version


@then(parsers.parse('undo would undo "{first}" then "{second}"'))  # noqa: V103  # pytest-bdd reads it
def then_labels(ctx, first, second):
    assert ctx[_SVC].history(ctx[_GEAR])[0] == [first, second]


@then(parsers.parse('the answer is "{message}"'))  # noqa: V103  # pytest-bdd reads it
def then_answer(ctx, message):
    assert ctx[_RESULT].error == message
    assert not ctx[_RESULT].ok


@then(parsers.parse('the layout was told "{new}" is "{old}" again'))  # noqa: V103
def then_layout(ctx, new, old):
    assert ctx[_RENAMES][-1] == (ctx[_GEAR], {_uri(new): _uri(old)})
