"""What a load keeps that the model cannot represent (the residue), on the native path.

The rdflib path is the oracle: whatever a Turtle or RDF/XML file leaves as residue when
rdflib reads it, the native (pyoxigraph) load must leave too, with blank nodes compared by
shape because each parse names them its own way.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import rdflib
from rdflib import OWL, RDF, Graph
from rdflib.compare import isomorphic

from ster import store

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

_UTF8 = "utf-8"
_RESIDUE_TRIPLES = 11  # the restriction (3) and the union with its two-cell list (8) of _RICH_TTL
_LIST_CELLS = 2  # the two members of that union
_FOO = "https://vocab.example/foo#"

# A restriction and a union class (blank-node class expressions), a vocabulary the model has
# never heard of, and a plain labelled class the model does represent.
_RICH_TTL = """\
@prefix owl:  <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd:  <http://www.w3.org/2001/XMLSchema#> .
@prefix ex:   <https://example.org/gear#> .
@prefix foo:  <https://vocab.example/foo#> .
ex:Tent a owl:Class ;
    rdfs:subClassOf [ a owl:Restriction ; owl:onProperty ex:madeOf ; owl:someValuesFrom ex:Fabric ] ;
    foo:rating "5"^^xsd:integer .
ex:Shelter a owl:Class ;
    owl:equivalentClass [ a owl:Class ; owl:unionOf ( ex:Tent ex:Cabin ) ] .
ex:Cabin a owl:Class ; rdfs:label "Cabin"@en .
"""

_RICH_XML = """\
<?xml version="1.0"?>
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
         xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#"
         xmlns:owl="http://www.w3.org/2002/07/owl#"
         xmlns:foo="https://vocab.example/foo#">
  <owl:Class rdf:about="https://example.org/gear#Tent">
    <rdfs:subClassOf>
      <owl:Restriction>
        <owl:onProperty rdf:resource="https://example.org/gear#madeOf"/>
        <owl:someValuesFrom rdf:resource="https://example.org/gear#Fabric"/>
      </owl:Restriction>
    </rdfs:subClassOf>
    <foo:rating>5</foo:rating>
  </owl:Class>
</rdf:RDF>
"""


def _write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding=_UTF8)
    return path


def _residue_graph(triples: list) -> Graph:
    graph = Graph()
    for triple in triples:
        graph.add(tuple(triple[:3]))
    return graph


def _oracle_residue(path: Path, fmt: str) -> Graph:
    """The residue rdflib's own parse leaves: the path every load took before the native one."""
    parsed = Graph()
    parsed.parse(str(path), format=fmt)
    return _residue_graph(store.graph_to_taxonomy(parsed).residue)


@pytest.mark.parametrize(
    ("name", "text", "fmt"),
    [("rich.ttl", _RICH_TTL, "turtle"), ("rich.rdf", _RICH_XML, "xml")],
)
def test_native_load_leaves_the_residue_rdflib_leaves(tmp_path: Path, name, text, fmt):
    path = _write(tmp_path, name, text)

    native = _residue_graph(store.load(path).residue)

    assert isomorphic(native, _oracle_residue(path, fmt))


def test_residue_holds_the_class_expressions_the_model_cannot_represent(tmp_path: Path):
    """Pinned, not just compared: a restriction and a union class are kept, shape and all."""
    path = _write(tmp_path, "rich.ttl", _RICH_TTL)

    residue = _residue_graph(store.load(path).residue)

    assert len(residue) == _RESIDUE_TRIPLES
    assert len(list(residue.subjects(OWL.onProperty, None))) == 1
    assert len(list(residue.subjects(OWL.someValuesFrom, None))) == 1
    assert len(list(residue.subjects(OWL.unionOf, None))) == 1
    assert len(list(residue.subjects(RDF.first, None))) == _LIST_CELLS


def test_what_the_model_represents_is_not_residue(tmp_path: Path):
    path = _write(tmp_path, "rich.ttl", _RICH_TTL)

    residue = _residue_graph(store.load(path).residue)

    assert (
        rdflib.URIRef("https://example.org/gear#Cabin"),
        rdflib.RDFS.label,
        rdflib.Literal("Cabin", lang="en"),
    ) not in residue
    # an annotation on a class the model does know is the model's, not residue
    assert not list(residue.triples((None, rdflib.URIRef(_FOO + "rating"), None)))


# The comment is an *attribute*, as foaf.rdf writes it: XML turns the newline inside an attribute
# value into a space, which rdflib does and pyoxigraph does not.
_COMMENT_XML = """\
<?xml version="1.0"?>
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
         xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#"
         xmlns:owl="http://www.w3.org/2002/07/owl#">
  <owl:ObjectProperty rdf:about="https://example.org/gear#maker"
      rdfs:comment="An agent that
made this thing."/>
</rdf:RDF>
"""


@pytest.fixture(autouse=True)  # noqa: V103  # pytest-collected fixture, never called by name
def _no_binary_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every load here parses, so what is measured is the parse and never a cached copy."""
    monkeypatch.setenv("STER_NO_CACHE", "1")


def test_a_native_load_does_not_parse_the_file_a_second_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """The residue used to be measured against a second, rdflib parse of the same file."""
    path = _write(tmp_path, "rich.ttl", _RICH_TTL)

    def refuse(_path: Path) -> Graph:
        raise AssertionError("the file was parsed a second time, by rdflib")

    monkeypatch.setattr("ster.store._load_save._parse_graph", refuse)

    taxonomy = store.load(path)

    assert len(taxonomy.residue) == _RESIDUE_TRIPLES


def test_a_multiline_literal_is_not_copied_into_the_residue_regression(tmp_path: Path):
    """Root cause: the model took its literals from pyoxigraph and the residue from rdflib, which
    reads a newline inside an attribute value differently, so the two spellings of one comment never
    matched and the rdflib one was kept as residue (62 comments of gr.rdf, 2 of foaf.rdf)."""
    path = _write(tmp_path, "comment.rdf", _COMMENT_XML)

    taxonomy = store.load(path)

    assert [t for t in taxonomy.residue if t[1] == rdflib.RDFS.comment] == []


def test_a_triple_written_twice_is_one_residue_triple(tmp_path: Path):
    """A graph is a set: rdflib dropped the repeat on parse, a stream of quads does not.

    About a subject the model has no place for, so the statement can only be residue."""
    line = f"ex:Thing <{_FOO}seeAlso> ex:Cabin .\n"
    path = _write(tmp_path, "twice.ttl", _RICH_TTL + line + line)

    residue = store.load(path).residue

    assert [str(t[1]) for t in residue].count(_FOO + "seeAlso") == 1
