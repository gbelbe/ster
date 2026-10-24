"""The schema a context file is classified against: what is copied from where, and what is not.

``_context_schema_graph`` decides which declarations of the editable file and of each context file
a context-only instance may be classified by. Only whole-project loads reached it, and they never
looked at the graph it returns, so a mutant dropping a schema type or copying a wrong triple lived
on (34 of its 54 mutants survived the last full pass).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from rdflib import OWL, RDF, RDFS, SKOS, Graph, Literal, URIRef

from ster import store
from ster.store import _load_save as ls

EX_ANIMAL_A_OWL_CLASS = "ex:Animal a owl:Class .\n"
EX_DOG_A_OWL_CLASS = "ex:Dog a owl:Class .\n"
ONE_TTL = "one.ttl"
EX_ONE_A_OWL_CLASS = "ex:One a owl:Class .\n"
TWO_TTL = "two.ttl"
THING = "Thing"
ANIMAL = "Animal"
BRAND = "Brand"

pytestmark = pytest.mark.mutation

EX = "https://example.org/"
PREFIXES = f"""\
@prefix owl: <{OWL}> .
@prefix rdfs: <{RDFS}> .
@prefix rdf: <{RDF}> .
@prefix skos: <{SKOS}> .
@prefix ex: <{EX}> .
"""


def ref(name: str) -> URIRef:
    return URIRef(EX + name)


def taxonomy_of(tmp_path: Path, body: str):
    path = tmp_path / "editable.ttl"
    path.write_text(PREFIXES + body)
    return store.load(path)


def context_file(tmp_path: Path, name: str, body: str) -> Path:
    path = tmp_path / name
    path.write_text(PREFIXES + body)
    return path


class RecordingProgress:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def starting(self, step: str, index: int, first: int, last: int) -> None:
        self.calls.append((step, index, first, last))


# ── the editable file's own schema ──────────────────────────────────────────


@pytest.mark.parametrize(
    "declaration",
    [
        "a owl:Class",
        "a rdfs:Class",
        "a owl:ObjectProperty",
        "a owl:DatatypeProperty",
        "a owl:AnnotationProperty",
    ],
)
def test_each_schema_type_of_the_editable_file_is_kept(tmp_path, declaration):
    taxonomy = taxonomy_of(tmp_path, f"ex:Thing {declaration} .\n")
    declared = set(ls._to_graph.taxonomy_to_graph(taxonomy))
    declared_types = {o for s, p, o in declared if s == ref(THING) and p == RDF.type}

    schema = ls._context_schema_graph(taxonomy, [])

    kept = set(schema.objects(ref(THING), RDF.type))
    assert kept
    assert kept <= declared_types


def test_an_individual_of_the_editable_file_is_not_schema(tmp_path):
    taxonomy = taxonomy_of(
        tmp_path,
        'ex:Dog a owl:Class .\nex:Rex a ex:Dog ; rdfs:label "Rex"@en .\n',
    )

    schema = ls._context_schema_graph(taxonomy, [])

    assert (ref("Dog"), RDF.type, OWL.Class) in schema
    assert not list(schema.triples((ref("Rex"), None, None)))


def test_a_concept_scheme_of_the_editable_file_is_not_schema(tmp_path):
    # SKOS schemes only count in a *context* file (see below)
    taxonomy = taxonomy_of(tmp_path, "ex:Scheme a skos:ConceptScheme .\n")

    schema = ls._context_schema_graph(taxonomy, [])

    assert not list(schema.triples((ref("Scheme"), None, None)))


def test_domain_range_and_subclass_statements_of_the_editable_file_are_kept(tmp_path):
    taxonomy = taxonomy_of(
        tmp_path,
        """\
ex:Animal a owl:Class .
ex:Dog a owl:Class ; rdfs:subClassOf ex:Animal .
ex:owns a owl:ObjectProperty ; rdfs:domain ex:Animal ; rdfs:range ex:Dog .
""",
    )

    schema = ls._context_schema_graph(taxonomy, [])

    assert (ref("Dog"), RDFS.subClassOf, ref(ANIMAL)) in schema
    assert (ref("owns"), RDFS.domain, ref(ANIMAL)) in schema
    assert (ref("owns"), RDFS.range, ref("Dog")) in schema


def test_other_statements_of_the_editable_file_are_not_copied(tmp_path):
    taxonomy = taxonomy_of(
        tmp_path,
        'ex:Animal a owl:Class ; rdfs:label "Animal"@en ; rdfs:comment "a thing" .\n',
    )

    schema = ls._context_schema_graph(taxonomy, [])

    assert (ref(ANIMAL), RDFS.label, Literal(ANIMAL, lang="en")) not in schema
    assert not list(schema.triples((None, RDFS.comment, None)))


def test_no_context_means_only_the_editable_files_schema(tmp_path):
    taxonomy = taxonomy_of(tmp_path, EX_ANIMAL_A_OWL_CLASS)

    schema = ls._context_schema_graph(taxonomy, [])

    assert (ref(ANIMAL), RDF.type, OWL.Class) in schema


# ── what a context file adds ─────────────────────────────────────────────────


def test_every_statement_about_a_context_schema_subject_is_copied(tmp_path):
    taxonomy = taxonomy_of(tmp_path, EX_ANIMAL_A_OWL_CLASS)
    context = context_file(
        tmp_path,
        "vocab.ttl",
        'ex:Brand a owl:Class ; rdfs:label "Brand"@en ; rdfs:comment "a brand" .\n',
    )

    schema = ls._context_schema_graph(taxonomy, [context])

    assert (ref(BRAND), RDF.type, OWL.Class) in schema
    assert (ref(BRAND), RDFS.label, Literal(BRAND, lang="en")) in schema
    assert (ref(BRAND), RDFS.comment, Literal("a brand")) in schema


@pytest.mark.parametrize(
    "kind",
    [
        "owl:Class",
        "rdfs:Class",
        "owl:ObjectProperty",
        "owl:DatatypeProperty",
        "owl:AnnotationProperty",
        "skos:ConceptScheme",
    ],
)
def test_each_schema_type_of_a_context_file_is_recognised(tmp_path, kind):
    taxonomy = taxonomy_of(tmp_path, EX_ANIMAL_A_OWL_CLASS)
    context = context_file(tmp_path, "vocab.ttl", f'ex:Thing a {kind} ; rdfs:label "t" .\n')

    schema = ls._context_schema_graph(taxonomy, [context])

    assert (ref(THING), RDFS.label, Literal("t")) in schema


def test_a_context_instance_is_not_schema_and_its_other_statements_stay_out(tmp_path):
    taxonomy = taxonomy_of(tmp_path, EX_DOG_A_OWL_CLASS)
    context = context_file(
        tmp_path,
        "data.ttl",
        'ex:Rex a ex:Dog ; rdfs:label "Rex"@en ; ex:owner ex:Alice .\n',
    )

    schema = ls._context_schema_graph(taxonomy, [context])

    assert not list(schema.triples((ref("Rex"), None, None)))


def test_an_instance_beside_a_class_in_the_same_context_file_is_still_not_schema(tmp_path):
    # the file declares a schema subject, which must not make every other subject of it schema
    taxonomy = taxonomy_of(tmp_path, EX_DOG_A_OWL_CLASS)
    context = context_file(
        tmp_path,
        "mixed.ttl",
        'ex:Brand a owl:Class ; rdfs:label "Brand" .\nex:Rex a ex:Dog ; rdfs:label "Rex" .\n',
    )

    schema = ls._context_schema_graph(taxonomy, [context])

    assert (ref(BRAND), RDFS.label, Literal(BRAND)) in schema
    assert not list(schema.triples((ref("Rex"), None, None)))


def test_an_instance_that_merely_points_at_a_schema_type_is_not_schema(tmp_path):
    # it is the subject's own rdf:type that counts, not what any of its statements point at
    taxonomy = taxonomy_of(tmp_path, EX_DOG_A_OWL_CLASS)
    context = context_file(
        tmp_path, "points.ttl", 'ex:Rex a ex:Dog ; ex:kind owl:Class ; rdfs:label "Rex" .\n'
    )

    schema = ls._context_schema_graph(taxonomy, [context])

    assert not list(schema.triples((ref("Rex"), None, None)))


def test_the_schema_type_of_a_subject_is_its_rdf_type_not_its_first_statement(
    tmp_path, monkeypatch
):
    # a graph whose first statement about the subject is a label: the type must still be what is kept
    taxonomy = taxonomy_of(tmp_path, EX_DOG_A_OWL_CLASS)
    source = Graph()
    source.add((ref(THING), RDFS.label, Literal("a thing")))
    source.add((ref(THING), RDF.type, OWL.Class))
    monkeypatch.setattr(ls._to_graph, "taxonomy_to_graph", lambda _taxonomy: source)

    schema = ls._context_schema_graph(taxonomy, [])

    assert list(schema.objects(ref(THING), RDF.type)) == [OWL.Class]
    assert (ref(THING), RDF.type, Literal("a thing")) not in schema


def test_domain_range_and_subclass_statements_of_any_context_subject_are_copied(tmp_path):
    taxonomy = taxonomy_of(tmp_path, EX_DOG_A_OWL_CLASS)
    # none of these subjects is declared in the context file: the predicate alone qualifies
    context = context_file(
        tmp_path,
        "links.ttl",
        """\
ex:Puppy rdfs:subClassOf ex:Dog .
ex:owns rdfs:domain ex:Person ; rdfs:range ex:Dog .
ex:Rex ex:friend ex:Fido .
""",
    )

    schema = ls._context_schema_graph(taxonomy, [context])

    assert (ref("Puppy"), RDFS.subClassOf, ref("Dog")) in schema
    assert (ref("owns"), RDFS.domain, ref("Person")) in schema
    assert (ref("owns"), RDFS.range, ref("Dog")) in schema
    assert not list(schema.triples((ref("Rex"), None, None)))


def test_a_subject_with_a_schema_type_among_several_is_schema(tmp_path):
    taxonomy = taxonomy_of(tmp_path, EX_DOG_A_OWL_CLASS)
    context = context_file(
        tmp_path, "mixed.ttl", 'ex:Brand a ex:Dog , owl:Class ; rdfs:label "Brand" .\n'
    )

    schema = ls._context_schema_graph(taxonomy, [context])

    assert (ref(BRAND), RDFS.label, Literal(BRAND)) in schema


def test_every_context_file_contributes(tmp_path):
    taxonomy = taxonomy_of(tmp_path, EX_DOG_A_OWL_CLASS)
    first = context_file(tmp_path, ONE_TTL, EX_ONE_A_OWL_CLASS)
    second = context_file(tmp_path, TWO_TTL, "ex:Two a owl:ObjectProperty .\n")

    schema = ls._context_schema_graph(taxonomy, [first, second])

    assert (ref("One"), RDF.type, OWL.Class) in schema
    assert (ref("Two"), RDF.type, OWL.ObjectProperty) in schema


# ── the files read are handed on, and progress is reported ───────────────────


def test_each_file_read_is_kept_for_the_merge_that_follows(tmp_path):
    taxonomy = taxonomy_of(tmp_path, EX_DOG_A_OWL_CLASS)
    first = context_file(tmp_path, ONE_TTL, EX_ONE_A_OWL_CLASS)
    second = context_file(tmp_path, TWO_TTL, "ex:Two a owl:Class .\n")
    parsed: dict[Path, Graph] = {}

    ls._context_schema_graph(taxonomy, [first, second], parsed)

    assert list(parsed) == [first, second]
    assert (ref("One"), RDF.type, OWL.Class) in parsed[first]
    assert (ref("Two"), RDF.type, OWL.Class) in parsed[second]
    assert (ref("Two"), RDF.type, OWL.Class) not in parsed[first]


def test_a_path_given_as_text_is_keyed_as_a_path(tmp_path):
    taxonomy = taxonomy_of(tmp_path, EX_DOG_A_OWL_CLASS)
    context = context_file(tmp_path, ONE_TTL, EX_ONE_A_OWL_CLASS)
    parsed: dict[Path, Graph] = {}

    ls._context_schema_graph(taxonomy, [str(context)], parsed)  # type: ignore[list-item]

    assert list(parsed) == [context]


def test_without_a_parsed_map_the_files_are_still_read(tmp_path):
    taxonomy = taxonomy_of(tmp_path, EX_DOG_A_OWL_CLASS)
    context = context_file(tmp_path, ONE_TTL, EX_ONE_A_OWL_CLASS)

    schema = ls._context_schema_graph(taxonomy, [context], None)

    assert (ref("One"), RDF.type, OWL.Class) in schema


def test_progress_is_reported_before_each_file_is_read(tmp_path):
    taxonomy = taxonomy_of(tmp_path, EX_DOG_A_OWL_CLASS)
    first = context_file(tmp_path, ONE_TTL, EX_ONE_A_OWL_CLASS)
    second = context_file(tmp_path, TWO_TTL, "ex:Two a owl:Class .\n")
    progress = RecordingProgress()

    ls._context_schema_graph(taxonomy, [first, second], None, progress)  # type: ignore[arg-type]

    assert progress.calls == [
        ("Reading", 0, ls._MAIN_SHARE, ls._READING_END),
        ("Reading", 1, ls._MAIN_SHARE, ls._READING_END),
    ]


def test_no_progress_object_is_needed(tmp_path):
    taxonomy = taxonomy_of(tmp_path, EX_DOG_A_OWL_CLASS)
    context = context_file(tmp_path, ONE_TTL, EX_ONE_A_OWL_CLASS)

    assert ls._context_schema_graph(taxonomy, [context], None, None) is not None
