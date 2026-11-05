"""What any FileActivity, Validator and TaxonomyGraphs does, run against the real adapter and the fake.

The core owns these ports and tests against either: this is the proof that the two behave alike, so a test that
uses the fake says what the real one would. (The repository has its own: ``tests/taxonomy_store``.)
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
import rdflib

from ster.core.validation import SkosValidatorAdapter
from ster.git.activity import GitActivity
from ster.model import Label, LabelType, RDFClass, Taxonomy
from ster.store.graphs import StoreGraphs
from ster.validator import ValidationIssue
from tests.support.fake_ports import FakeActivity, FakeGraphs, FakeValidator

NS = "https://example.org/zoo#"
DOG = NS + "Dog"
UTF_8 = "utf-8"
ACTIVITY_KEYS = {"last", "total", "last_month"}
ISSUE = ValidationIssue(severity="warning", code="dup_pref_label", uri=DOG, message="two labels")


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, capture_output=True, check=True)


def _taxonomy() -> Taxonomy:
    taxonomy = Taxonomy()
    taxonomy.namespace_bindings[""] = NS
    taxonomy.ontology_uri = "https://example.org/zoo"
    taxonomy.owl_classes[DOG] = RDFClass(
        uri=DOG, labels=[Label(lang="en", value="Dog", type=LabelType.PREF)]
    )
    return taxonomy


# ── FileActivity ──────────────────────────────────────────────────────────────


@pytest.fixture(params=["git", "fake"])
def activity(request, tmp_path: Path):
    """``(port, a file it knows, a file it does not)``."""
    known = tmp_path / "known" / "o.ttl"
    known.parent.mkdir()
    known.write_text("v1", encoding=UTF_8)
    unknown = tmp_path / "loose.ttl"
    unknown.write_text("x", encoding=UTF_8)
    if request.param == "fake":
        return (
            FakeActivity({known: {"last": "2026-01-02", "total": 1, "last_month": 1}}),
            known,
            unknown,
        )
    _git(known.parent, "init")
    _git(known.parent, "config", "user.email", "t@example.org")
    _git(known.parent, "config", "user.name", "Tester")
    _git(known.parent, "add", "o.ttl")
    _git(known.parent, "commit", "-m", "one")
    return GitActivity(), known, unknown


def test_a_file_with_a_history_has_its_activity(activity) -> None:
    port, known, _unknown = activity

    answer = port.of(known)

    assert answer is not None
    assert set(answer) >= ACTIVITY_KEYS
    assert answer["total"] == 1


def test_a_file_with_no_history_has_none(activity) -> None:
    port, _known, unknown = activity

    assert port.of(unknown) is None


# ── Validator ─────────────────────────────────────────────────────────────────


@pytest.fixture(params=["skos", "fake"])
def validator(request):
    return SkosValidatorAdapter() if request.param == "skos" else FakeValidator()


def test_a_sound_taxonomy_has_no_issue(validator) -> None:
    assert validator.check(_taxonomy()) == ()


def test_the_answer_is_a_tuple_of_issues(validator) -> None:
    answer = validator.check(_taxonomy())

    assert isinstance(answer, tuple)
    assert all(isinstance(issue, ValidationIssue) for issue in answer)


def test_checking_reads_and_does_not_change_the_taxonomy(validator) -> None:
    taxonomy = _taxonomy()

    validator.check(taxonomy)

    assert list(taxonomy.owl_classes) == [DOG]


def test_the_fake_reports_the_issues_it_was_given() -> None:
    assert FakeValidator((ISSUE,)).check(_taxonomy()) == (ISSUE,)


# ── TaxonomyGraphs ────────────────────────────────────────────────────────────


@pytest.fixture(params=["store", "fake"])
def graphs(request):
    if request.param == "store":
        return StoreGraphs()
    held = rdflib.Graph()
    held.add((rdflib.URIRef(DOG), rdflib.RDF.type, rdflib.OWL.Class))
    return FakeGraphs(held)


def test_the_taxonomy_graph_is_an_rdflib_graph(graphs) -> None:
    assert isinstance(graphs.graph(_taxonomy()), rdflib.Graph)


def test_the_full_graph_holds_everything_the_graph_does(graphs) -> None:
    taxonomy = _taxonomy()

    graph, full = graphs.graph(taxonomy), graphs.full_graph(taxonomy)

    assert isinstance(full, rdflib.Graph)
    assert set(graph) <= set(full)


def test_the_taxonomy_graph_says_what_the_class_is(graphs) -> None:
    assert (rdflib.URIRef(DOG), rdflib.RDF.type, rdflib.OWL.Class) in graphs.graph(_taxonomy())
