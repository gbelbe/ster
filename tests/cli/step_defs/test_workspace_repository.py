"""BDD step definitions for tests/features/core/workspace_repository.feature."""

from __future__ import annotations

from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster import ask
from ster.cli import _workspace_ui
from ster.domain.skos import concept_scheme_uri
from ster.model import Concept, ConceptScheme, Label, Taxonomy
from ster.store.repository import InMemoryRepository
from ster.workspace import TaxonomyWorkspace

scenarios("../../features/core/workspace_repository.feature")

BASE = "https://example.org/w#"
TOP = BASE + "Top"
CHILD = BASE + "Child"
LOOP_A = BASE + "LoopA"
LOOP_B = BASE + "LoopB"
SCHEMES = {"a.ttl": BASE + "S", "b.ttl": BASE + "T"}
REPOSITORY = "repository"
WORKSPACE = "workspace"
TAXONOMY = "taxonomy"
FILES = "files"
MAPPED = """\
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix t: <https://example.org/t/> .
@prefix other: <https://other.org/> .

t:Scheme a skos:ConceptScheme ; skos:hasTopConcept t:A .
t:A a skos:Concept ; skos:inScheme t:Scheme ; skos:topConceptOf t:Scheme ;
    skos:prefLabel "A"@en ; skos:exactMatch other:B .
"""
DEFINES = """\
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix other: <https://other.org/> .

other:Scheme a skos:ConceptScheme ; skos:hasTopConcept other:B .
other:B a skos:Concept ; skos:inScheme other:Scheme ; skos:topConceptOf other:Scheme ;
    skos:prefLabel "B"@en .
"""


@pytest.fixture
def ctx() -> dict:
    return {}


def _taxonomy(scheme: str) -> Taxonomy:
    taxonomy = Taxonomy()
    taxonomy.schemes[scheme] = ConceptScheme(uri=scheme, labels=[Label("en", "Scheme")])
    taxonomy.concepts[TOP] = Concept(
        uri=TOP, labels=[Label("en", "Top")], top_concept_of=scheme, narrower=[CHILD]
    )
    taxonomy.concepts[CHILD] = Concept(uri=CHILD, labels=[Label("en", "Child")], broader=[TOP])
    return taxonomy


def _paths(*names: str) -> list[Path]:
    return [Path(name) for name in names]


@given(parsers.parse('a repository holding the files "{first}" and "{second}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def given_repository(ctx: dict, first: str, second: str) -> None:
    ctx[REPOSITORY] = InMemoryRepository(
        {Path(name): _taxonomy(SCHEMES[name]) for name in (first, second)}
    )


@given(parsers.parse('a workspace opened on "{name}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def given_workspace_one(ctx: dict, name: str) -> None:
    ctx[WORKSPACE] = TaxonomyWorkspace.from_files(_paths(name), ctx[REPOSITORY])


@given(parsers.parse('a workspace opened on both files "{first}" and "{second}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def given_workspace_two(ctx: dict, first: str, second: str) -> None:
    ctx[WORKSPACE] = TaxonomyWorkspace.from_files(_paths(first, second), ctx[REPOSITORY])


@given(parsers.parse('the top concept of "{name}" is renamed "{label}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def given_renamed(ctx: dict, name: str, label: str) -> None:
    ctx[WORKSPACE].taxonomies[Path(name)].concepts[TOP].labels[0].value = label


@given(parsers.parse('the top concept of every file is renamed "{label}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def given_all_renamed(ctx: dict, label: str) -> None:
    for taxonomy in ctx[WORKSPACE].taxonomies.values():
        taxonomy.concepts[TOP].labels[0].value = label


@given("a taxonomy whose two concepts are each other's parents")  # noqa: V103  # pytest-bdd step, collected by decorator
def given_loop(ctx: dict) -> None:
    taxonomy = Taxonomy()
    taxonomy.concepts[LOOP_A] = Concept(uri=LOOP_A, labels=[Label("en", "A")], broader=[LOOP_B])
    taxonomy.concepts[LOOP_B] = Concept(uri=LOOP_B, labels=[Label("en", "B")], broader=[LOOP_A])
    ctx[TAXONOMY] = taxonomy


@given("two files on disk, one mapping to a concept the other defines")  # noqa: V103  # pytest-bdd step, collected by decorator
def given_files_on_disk(ctx: dict, tmp_path: Path) -> None:
    first, second = tmp_path / "mapped.ttl", tmp_path / "defines.ttl"
    first.write_text(MAPPED, encoding="utf-8")
    second.write_text(DEFINES, encoding="utf-8")
    ctx[FILES] = (first, second)


@when(parsers.parse('the workspace opens "{first}" and "{second}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def when_opens(ctx: dict, first: str, second: str) -> None:
    ctx[WORKSPACE] = TaxonomyWorkspace.from_files(_paths(first, second), ctx[REPOSITORY])


@when(parsers.parse('the file "{name}" is added to the workspace'))  # noqa: V103  # pytest-bdd step, collected by decorator
def when_added(ctx: dict, name: str) -> None:
    ctx[WORKSPACE].add_file(Path(name), ctx[REPOSITORY])


@when(parsers.parse('the workspace saves "{name}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def when_saves(ctx: dict, name: str) -> None:
    ctx[WORKSPACE].save_file(Path(name), ctx[REPOSITORY])


@when("the workspace saves everything")  # noqa: V103  # pytest-bdd step, collected by decorator
def when_saves_all(ctx: dict) -> None:
    ctx[WORKSPACE].save_all(ctx[REPOSITORY])


@when("the editor opens only the first")  # noqa: V103  # pytest-bdd step, collected by decorator
def when_opens_first(ctx: dict) -> None:
    first, _second = ctx[FILES]
    ctx[WORKSPACE] = _workspace_ui._load_workspace([first], [first])


@when("the editor opens only the first and the reader agrees to load the rest")  # noqa: V103  # pytest-bdd step, collected by decorator
def when_opens_and_agrees(ctx: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    first, second = ctx[FILES]
    monkeypatch.setattr(ask, "confirm", lambda *_a, **_k: True)
    ctx[WORKSPACE] = _workspace_ui._load_workspace([first], [first, second])


@then(parsers.parse('the workspace holds "{first}" and "{second}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def then_holds_two(ctx: dict, first: str, second: str) -> None:
    assert list(ctx[WORKSPACE].taxonomies) == _paths(first, second)


@then("the workspace holds the first file")  # noqa: V103  # pytest-bdd step, collected by decorator
def then_holds_first(ctx: dict) -> None:
    first, _second = ctx[FILES]
    assert list(ctx[WORKSPACE].taxonomies) == [first]


@then("the workspace holds both files")  # noqa: V103  # pytest-bdd step, collected by decorator
def then_holds_both(ctx: dict) -> None:
    assert list(ctx[WORKSPACE].taxonomies) == list(ctx[FILES])


@then(parsers.parse('the repository holds the top concept of "{name}" as "{label}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def then_repository_holds(ctx: dict, name: str, label: str) -> None:
    assert ctx[REPOSITORY].load(Path(name)).concepts[TOP].labels[0].value == label


@then('the scheme of the child concept is the scheme of "a.ttl"')  # noqa: V103  # pytest-bdd step, collected by decorator
def then_scheme_found(ctx: dict) -> None:
    assert ctx[WORKSPACE].concept_scheme_uri(CHILD) == SCHEMES["a.ttl"]


@then("an unknown concept has no scheme")  # noqa: V103  # pytest-bdd step, collected by decorator
def then_unknown(ctx: dict) -> None:
    assert ctx[WORKSPACE].concept_scheme_uri(BASE + "Unknown") is None
    assert concept_scheme_uri(Taxonomy(), BASE + "Unknown") is None


@then("neither of them has a scheme")  # noqa: V103  # pytest-bdd step, collected by decorator
def then_loop_has_none(ctx: dict) -> None:
    assert concept_scheme_uri(ctx[TAXONOMY], LOOP_A) is None
    assert concept_scheme_uri(ctx[TAXONOMY], LOOP_B) is None
