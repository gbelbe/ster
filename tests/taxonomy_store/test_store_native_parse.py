"""Unit tests for the native (pyoxigraph) parse path in :mod:`ster.store`."""

from __future__ import annotations

from pathlib import Path

import pytest
import rdflib

from ster import store

A_TTL = "a.ttl"
TURTLE = "turtle"

_TTL = (
    "@prefix skos: <http://www.w3.org/2004/02/skos/core#> .\n"
    "@prefix gear: <https://example.org/gear#> .\n"
    'gear:Tent a skos:Concept ; skos:prefLabel "Tent"@en, "Tente"@fr .\n'
    'gear:Dome a skos:Concept ; skos:prefLabel "Dome"@en ; skos:broader gear:Tent .\n'
)

_NT = (
    "<https://example.org/gear#Tent> "
    "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type> "
    "<http://www.w3.org/2004/02/skos/core#Concept> .\n"
)

_XML = (
    '<?xml version="1.0"?>\n'
    '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"\n'
    '         xmlns:skos="http://www.w3.org/2004/02/skos/core#"\n'
    '         xmlns:gear="https://example.org/gear#">\n'
    '  <skos:Concept rdf:about="https://example.org/gear#Tent"/>\n'
    "</rdf:RDF>\n"
)


def _write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("name", "text", "fmt"),
    [(A_TTL, _TTL, TURTLE), ("a.nt", _NT, "nt"), ("a.rdf", _XML, "xml")],
)
def test_native_index_matches_rdflib(tmp_path: Path, name, text, fmt):
    """The native index must carry the same triples as rdflib's."""
    path = _write(tmp_path, name, text)

    native = store._native_index(fmt, path)
    assert native is not None
    (index, by_type, _refs), _ns = native

    graph = rdflib.Graph()
    graph.parse(str(path), format=fmt)
    ref_index, ref_by_type, _refs = store._graph_index(graph)

    assert set(index) == set(ref_index)
    assert {k: sorted(v) for k, v in by_type.items()} == {
        k: sorted(v) for k, v in ref_by_type.items()
    }
    for uri in ref_index:
        assert sorted(map(str, index[uri])) == sorted(map(str, ref_index[uri]))


def test_native_index_preserves_language_tags(tmp_path: Path):
    """@en / @fr must survive the Rust->Python conversion as rdflib Literals."""
    path = _write(tmp_path, A_TTL, _TTL)

    (index, _by_type, _refs), _ns = store._native_index(TURTLE, path)

    labels = [
        obj for _p, obj in index["https://example.org/gear#Tent"] if isinstance(obj, rdflib.Literal)
    ]
    assert {lit.language for lit in labels} == {"en", "fr"}


def test_native_index_returns_none_for_unsupported_format(tmp_path: Path):
    """An unmapped format must hand back to the rdflib path, not raise."""
    path = _write(tmp_path, "a.jsonld", "{}")

    assert store._native_index("json-ld", path) is None


def test_native_index_raises_on_a_parse_error(tmp_path: Path):
    """A file the Rust parser rejects is reported, not handed to a more lenient parser."""
    path = _write(tmp_path, "bad.ttl", "@prefix ex: <https://example.org/> .\nex:A a ex:B\n")

    with pytest.raises(ValueError, match="line"):
        store._native_index(TURTLE, path)


def test_native_turtle_captures_file_prefixes(tmp_path: Path):
    path = _write(tmp_path, A_TTL, _TTL)

    _parsed, ns_graph = store._native_index(TURTLE, path)

    bindings = {str(p): str(n) for p, n in ns_graph.namespace_manager.namespaces()}
    assert bindings["gear"] == "https://example.org/gear#"


def test_native_rdfxml_captures_xmlns_prefixes(tmp_path: Path):
    """RDF/XML prefixes come from an expat scan; pyoxigraph does not report them."""
    path = _write(tmp_path, "a.rdf", _XML)

    _parsed, ns_graph = store._native_index("xml", path)

    bindings = {str(p): str(n) for p, n in ns_graph.namespace_manager.namespaces()}
    assert bindings["gear"] == "https://example.org/gear#"


def test_load_matches_rdflib_for_a_clashing_prefix(tmp_path: Path):
    """rdflib rebinds a file's "geo" to "geo1"; the native path must not diverge."""
    text = (
        "@prefix skos: <http://www.w3.org/2004/02/skos/core#> .\n"
        "@prefix geo: <http://www.w3.org/2003/01/geo/wgs84_pos#> .\n"
        "@prefix ex: <https://example.org/x#> .\n"
        'ex:P a skos:Concept ; geo:lat "1.0" .\n'
    )
    path = _write(tmp_path, "clash.ttl", text)

    taxonomy = store.load(path)

    graph = rdflib.Graph()
    graph.parse(str(path), format=TURTLE)
    assert taxonomy.namespace_bindings == store.graph_to_taxonomy(graph).namespace_bindings


def test_rdfxml_with_a_doctype_falls_back(tmp_path: Path):
    """A DTD is the vector for entity-expansion attacks, so it is refused here.

    Returning None hands the file to rdflib, which still opens it — the file is
    not rejected, only this reader declines to be the one to scan it.
    """
    text = _XML.replace(
        '<?xml version="1.0"?>\n',
        '<?xml version="1.0"?>\n<!DOCTYPE rdf:RDF [<!ENTITY a "b">]>\n',
    )
    path = _write(tmp_path, "doctype.rdf", text)

    assert store._xmlns_prefixes(path) is None
    assert store._native_index("xml", path) is None


_RELATIVE_TTL = (
    "@prefix skos: <http://www.w3.org/2004/02/skos/core#> .\n"
    '<mytaxo/tent> a skos:Concept ; skos:prefLabel "Tent"@en .\n'
)


def _rdflib_subjects(path: Path) -> set[str]:
    graph = rdflib.Graph()
    graph.parse(str(path), format=TURTLE)
    return {str(s) for s in graph.subjects()}


def test_native_index_resolves_relative_iris_against_the_file_regression(tmp_path: Path):
    """Root cause: pyoxigraph was given no base IRI, so it rejected `<mytaxo/tent>` outright
    ("No scheme found in an absolute IRI") and every such file silently took the slow rdflib path."""
    path = _write(tmp_path, "relative.ttl", _RELATIVE_TTL)

    native = store._native_index(TURTLE, path)

    assert native is not None
    (index, _by_type, _refs), _ns = native
    assert set(index) == _rdflib_subjects(path)


def test_native_index_resolves_relative_iris_like_rdflib_in_a_subfolder(tmp_path: Path):
    """The base is the file itself, not the working directory: the same text in another folder
    gives subjects under that folder."""
    sub = tmp_path / "nested" / "deeper"
    sub.mkdir(parents=True)
    path = _write(sub, "relative.ttl", _RELATIVE_TTL)

    (index, _by_type, _refs), _ns = store._native_index(TURTLE, path)

    assert set(index) == _rdflib_subjects(path)
    assert all("/nested/deeper/mytaxo/tent" in uri for uri in index)


def test_native_index_honours_an_explicit_base(tmp_path: Path):
    """A file's own @base wins over the file location."""
    text = "@base <https://example.org/b/> .\n" + _RELATIVE_TTL
    path = _write(tmp_path, "based.ttl", text)

    (index, _by_type, _refs), _ns = store._native_index(TURTLE, path)

    assert set(index) == {"https://example.org/b/mytaxo/tent"}


@pytest.mark.parametrize(("name", "text", "fmt"), [(A_TTL, _TTL, TURTLE), ("a.rdf", _XML, "xml")])
def test_an_absolute_iri_is_not_rebased(tmp_path: Path, name, text, fmt):
    """The base only fills in relative IRIs; absolute ones stay exactly as written."""
    path = _write(tmp_path, name, text)

    (index, _by_type, _refs), _ns = store._native_index(fmt, path)

    assert all(uri.startswith("https://example.org/gear#") for uri in index)
