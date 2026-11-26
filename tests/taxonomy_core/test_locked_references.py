"""Which read-only files a rename would leave pointing at the old URI."""

from __future__ import annotations

from pathlib import Path

import pytest
from rdflib import BNode, Literal, URIRef

from ster.core.locked_references import dangling_message, locked_references
from ster.model import Taxonomy

NS = "https://example.org/"
OLD, NEW, OTHER = URIRef(NS + "Person"), NS + "Human", URIRef(NS + "Other")
PLACES, PARTS = Path("/work/places.ttl"), Path("/work/parts.ttl")
RDF_TYPE, SUBCLASS = (
    URIRef("http://www.w3.org/1999/02/22-rdf-syntax-ns#type"),
    URIRef("http://www.w3.org/2000/01/rdf-schema#subClassOf"),
)
RENAMES = {str(OLD): NEW}

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests


def _taxonomy(
    baselines: dict[Path, set[tuple]], unlocked: tuple[Path, ...] = (), residue=None
) -> Taxonomy:
    taxonomy = Taxonomy()
    taxonomy.context_files = list(baselines)
    taxonomy.context_baseline = baselines
    taxonomy.context_residue = residue or {}
    taxonomy.set_unlocked(unlocked)
    return taxonomy


def test_a_statement_with_the_old_uri_as_object_in_a_read_only_file_is_found() -> None:
    taxonomy = _taxonomy({PLACES: {(URIRef(NS + "alice"), RDF_TYPE, OLD)}})

    assert locked_references(taxonomy, RENAMES) == {PLACES: 1}


def test_a_statement_with_the_old_uri_as_subject_is_found() -> None:
    taxonomy = _taxonomy({PLACES: {(OLD, SUBCLASS, OTHER)}})

    assert locked_references(taxonomy, RENAMES) == {PLACES: 1}


def test_a_statement_with_the_old_uri_as_predicate_is_found() -> None:
    taxonomy = _taxonomy({PLACES: {(OTHER, OLD, Literal("x"))}})

    assert locked_references(taxonomy, RENAMES) == {PLACES: 1}


def test_each_statement_is_counted_once_and_each_file_apart() -> None:
    taxonomy = _taxonomy(
        {
            PLACES: {(OTHER, RDF_TYPE, OLD), (OTHER, SUBCLASS, OLD)},
            PARTS: {(OLD, SUBCLASS, OLD)},
        }
    )

    assert locked_references(taxonomy, RENAMES) == {PLACES: 2, PARTS: 1}


def test_an_unlocked_file_is_not_reported_because_the_rename_writes_it() -> None:
    taxonomy = _taxonomy({PLACES: {(OTHER, RDF_TYPE, OLD)}}, unlocked=(PLACES,))

    assert locked_references(taxonomy, RENAMES) == {}


def test_a_read_only_file_that_never_mentions_the_uri_is_not_reported() -> None:
    taxonomy = _taxonomy({PLACES: {(OTHER, RDF_TYPE, URIRef(NS + "Unrelated"))}})

    assert locked_references(taxonomy, RENAMES) == {}


def test_a_uri_that_only_begins_like_the_old_one_is_not_a_reference() -> None:
    taxonomy = _taxonomy({PLACES: {(OTHER, RDF_TYPE, URIRef(str(OLD) + "Extra"))}})

    assert locked_references(taxonomy, RENAMES) == {}


def test_a_statement_with_a_blank_node_that_the_file_keeps_aside_is_found() -> None:
    residue = {PLACES: [(BNode("b"), SUBCLASS, OLD)]}
    taxonomy = _taxonomy({PLACES: set()}, residue=residue)

    assert locked_references(taxonomy, RENAMES) == {PLACES: 1}


def test_only_the_three_terms_of_a_statement_are_looked_at() -> None:
    taxonomy = _taxonomy(
        {PLACES: {(OTHER, RDF_TYPE, OTHER, OLD)}}
    )  # a fourth term is not a reference

    assert locked_references(taxonomy, RENAMES) == {}


def test_a_read_only_file_after_an_unlocked_one_is_still_looked_at() -> None:
    taxonomy = _taxonomy(
        {PARTS: {(OTHER, RDF_TYPE, OLD)}, PLACES: {(OTHER, RDF_TYPE, OLD)}}, unlocked=(PARTS,)
    )

    assert locked_references(taxonomy, RENAMES) == {PLACES: 1}


def test_a_file_known_only_by_its_kept_aside_statements_is_looked_at() -> None:
    taxonomy = _taxonomy({PLACES: set()}, residue={PLACES: [(BNode("b"), SUBCLASS, OLD)]})
    taxonomy.context_baseline = {}  # no ground statements were recorded for it at all

    assert locked_references(taxonomy, RENAMES) == {PLACES: 1}


def test_nothing_renamed_means_nothing_is_dangling() -> None:
    taxonomy = _taxonomy({PLACES: {(OTHER, RDF_TYPE, OLD)}})

    assert locked_references(taxonomy, {}) == {}


def test_every_old_uri_of_a_batch_of_renames_is_looked_for() -> None:
    other_new = NS + "Different"
    taxonomy = _taxonomy({PLACES: {(OTHER, RDF_TYPE, OTHER)}})

    assert locked_references(taxonomy, {**RENAMES, str(OTHER): other_new}) == {PLACES: 1}


THIRD = Path("/work/third.ttl")


@pytest.mark.parametrize(
    ("renames", "found", "expected"),
    [
        (
            RENAMES,
            {PLACES: 1},
            "Renaming Person would leave 1 statement in places.ttl pointing at the old name, "
            "and places.ttl is read-only. Unlock it first.",
        ),
        (
            RENAMES,
            {PLACES: 2, PARTS: 1},
            "Renaming Person would leave 2 statements in places.ttl and 1 statement in parts.ttl "
            "pointing at the old name, and they are read-only. Unlock them first.",
        ),
        (
            RENAMES,
            {PLACES: 1, PARTS: 2, THIRD: 3},
            "Renaming Person would leave 1 statement in places.ttl, 2 statements in parts.ttl and "
            "3 statements in third.ttl pointing at the old name, and they are read-only. "
            "Unlock them first.",
        ),
        (
            {NS + "onto#Person": NEW},
            {PLACES: 1},
            "Renaming Person would leave 1 statement in places.ttl pointing at the old name, "
            "and places.ttl is read-only. Unlock it first.",
        ),
        (
            {"Person": "Human"},
            {PLACES: 1},
            "Renaming Person would leave 1 statement in places.ttl pointing at the old name, "
            "and places.ttl is read-only. Unlock it first.",
        ),
        (
            {NS + "a/b#Person": NEW},
            {PLACES: 1},
            "Renaming Person would leave 1 statement in places.ttl pointing at the old name, "
            "and places.ttl is read-only. Unlock it first.",
        ),
        (
            {str(OLD): NEW, str(OTHER): NS + "Different"},
            {PLACES: 3},
            "This rename would leave 3 statements in places.ttl pointing at the old names, "
            "and places.ttl is read-only. Unlock it first.",
        ),
    ],
)
def test_the_refusal_names_the_files_and_what_to_do(renames, found, expected) -> None:
    assert dangling_message(renames, found) == expected
