"""The native index builds each IRI once and still says exactly what the rdflib walk says."""

from __future__ import annotations

from pathlib import Path

import pyoxigraph as ox
import rdflib
from rdflib import RDF

from ster import store

TURTLE = "turtle"
RDF_TYPE = str(RDF.type)
THREE = 3

# (an explicit xsd:string is left out: the native path drops it on purpose, see _ox_term)
# every kind of term the index sees: a class hierarchy (named and blank), a domain and a range, a property that
# implies no class, a blank subject, a language-tagged, a typed and a plain literal
_TTL = """
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix ex: <https://example.org/e#> .

ex:Dog rdfs:subClassOf ex:Animal .
ex:Cat rdfs:subClassOf [ a owl:Restriction ] .
ex:owns rdfs:domain ex:Person ; rdfs:range ex:Animal .
ex:age rdfs:range xsd:integer .
ex:rex a ex:Dog ; ex:owns ex:rex ; skos:broader ex:Hidden ;
    rdfs:label "Rex"@en, "Rex" ; ex:age "7"^^xsd:integer ; ex:note "plain" .
[] a ex:Dog ; rdfs:label "anonymous" .
ex:a a ex:Dog . ex:b a ex:Dog . ex:c a ex:Cat .
"""


def _anonymous(pairs):
    """*pairs* in a fixed order, a blank node being only a blank node: each parser names its own."""
    shown = [(p, "_:blank" if isinstance(o, rdflib.BNode) else o) for p, o in pairs]
    return sorted(shown, key=repr)


def _native(tmp_path: Path):
    path = tmp_path / "g.ttl"
    path.write_text(_TTL, encoding="utf-8")
    native = store._native_index(TURTLE, path)
    assert native is not None
    return native[0], path


def _walked(path: Path):
    graph = rdflib.Graph()
    graph.parse(str(path), format=TURTLE)
    return store._graph_index(graph)


def test_the_classes_a_schema_predicate_implies_are_the_ones_rdflib_finds(tmp_path):
    (_index, _by_type, refs), path = _native(tmp_path)

    assert refs == _walked(path)[2]
    assert "https://example.org/e#Hidden" not in refs  # skos:broader implies no class
    assert {
        "https://example.org/e#Dog",
        "https://example.org/e#Animal",
        "https://example.org/e#Person",
        "https://example.org/e#Cat",
        "http://www.w3.org/2001/XMLSchema#integer",
    } <= refs


def test_the_subjects_of_each_type_are_the_ones_rdflib_finds(tmp_path):
    (_index, by_type, _refs), path = _native(tmp_path)

    expected = _walked(path)[1]

    assert {t: sorted(s) for t, s in by_type.items()} == {t: sorted(s) for t, s in expected.items()}


def test_every_named_subject_has_the_same_pairs_as_rdflib_gives(tmp_path):
    (index, _by_type, _refs), path = _native(tmp_path)

    expected = _walked(path)[0]

    assert set(index) == set(expected)  # a blank subject is in neither
    for subject, pairs in expected.items():
        assert _anonymous(index[subject]) == _anonymous(pairs)


def test_an_iri_said_many_times_is_one_object(tmp_path):
    (index, _by_type, _refs), _path = _native(tmp_path)

    types = [p for pairs in index.values() for p, _o in pairs if str(p) == RDF_TYPE]
    dogs = [
        o for pairs in index.values() for p, o in pairs if str(o) == "https://example.org/e#Dog"
    ]

    assert len(types) >= THREE
    assert all(t is types[0] for t in types)
    assert all(d is dogs[0] for d in dogs)


def test_a_quad_folded_on_its_own_gives_the_same_pair(tmp_path):
    quad = next(
        iter(
            ox.parse(
                b"<https://e/s> <https://e/p> <https://e/o> .\n", format=ox.RdfFormat.N_TRIPLES
            )
        )
    )
    index: dict = {}
    by_type: dict = {}
    refs: set = set()

    store._index_quad(quad, index, by_type, refs)

    assert list(index) == ["https://e/s"]
    assert index["https://e/s"] == [(rdflib.URIRef("https://e/p"), rdflib.URIRef("https://e/o"))]
    assert by_type == {} and refs == set()
