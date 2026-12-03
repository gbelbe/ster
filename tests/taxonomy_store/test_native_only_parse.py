"""A file in a format pyoxigraph reads is read by pyoxigraph alone: no rdflib parse behind it.

Which reader takes a file is decided by its format, before anything is parsed. A format
pyoxigraph cannot read (JSON-LD, N3, TriG, and RDF/XML carrying a DOCTYPE) goes to rdflib;
every other file goes to pyoxigraph, and if pyoxigraph rejects it the load reports that,
instead of quietly parsing the file again with a more lenient parser.
"""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from rdflib import Graph

from ster import store

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

_UTF8 = "utf-8"
_GEAR = "https://example.org/gear#"
_TENT = _GEAR + "Tent"
_NO_CACHE = "STER_NO_CACHE"

_TTL = (
    "@prefix skos: <http://www.w3.org/2004/02/skos/core#> .\n"
    "@prefix gear: <https://example.org/gear#> .\n"
    'gear:Tent a skos:Concept ; skos:prefLabel "Tent"@en .\n'
)
_NT = (
    "<https://example.org/gear#Tent> <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> "
    "<http://www.w3.org/2004/02/skos/core#Concept> .\n"
)
_XML = (
    '<?xml version="1.0"?>\n'
    '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"\n'
    '         xmlns:skos="http://www.w3.org/2004/02/skos/core#">\n'
    '  <skos:Concept rdf:about="https://example.org/gear#Tent"/>\n'
    "</rdf:RDF>\n"
)
_XML_WITH_DOCTYPE = _XML.replace(
    '<?xml version="1.0"?>\n', '<?xml version="1.0"?>\n<!DOCTYPE rdf:RDF [<!ENTITY a "b">]>\n'
)
_JSONLD = (
    '{"@context": {"skos": "http://www.w3.org/2004/02/skos/core#"},'
    ' "@id": "https://example.org/gear#Tent", "@type": "skos:Concept"}\n'
)
_N3 = _TTL  # N3 is a superset of Turtle: the same text is a valid N3 file

# Each is broken on its second line. pyoxigraph says which for Turtle and N-Triples; its RDF/XML
# errors name no line (rdflib's did), so there the message is only required to exist.
_BROKEN = {
    ".ttl": "@prefix ex: <https://example.org/> .\nex:A ex:B .\nex:C ex:D ex:E .\n",
    ".nt": "<https://example.org/a> <https://example.org/b> <https://example.org/c> .\nnot a triple\n",
    ".rdf": (
        '<?xml version="1.0"?>\n<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">\n'
        '  <rdf:Description rdf:about="https://example.org/a"></rdf:Wrong>\n</rdf:RDF>\n'
    ),
}
_BROKEN_LINE = {".ttl": 2, ".nt": 2}


def _write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding=_UTF8)
    return path


@pytest.fixture(autouse=True)  # noqa: V103  # pytest-collected fixture, never called by name
def _every_load_parses(monkeypatch: pytest.MonkeyPatch) -> None:
    """No binary cache: each load here parses, so what is measured is the parser."""
    monkeypatch.setenv(_NO_CACHE, "1")


@pytest.fixture  # noqa: V103  # pytest-collected fixture, never called by name
def no_rdflib_parse(monkeypatch: pytest.MonkeyPatch) -> None:
    """Any rdflib parse fails the test: it names the one reader that must not run."""

    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("rdflib parsed a file pyoxigraph reads")

    monkeypatch.setattr(Graph, "parse", refuse)
    monkeypatch.setattr("ster.store._load_save._parse_graph", refuse)


@pytest.mark.parametrize(
    ("name", "text"), [("a.ttl", _TTL), ("a.nt", _NT), ("a.rdf", _XML), ("a.owl", _XML)]
)
@pytest.mark.usefixtures("no_rdflib_parse")
def test_a_file_pyoxigraph_reads_never_reaches_the_rdflib_parser(tmp_path: Path, name, text):
    taxonomy = store.load(_write(tmp_path, name, text))

    assert _TENT in taxonomy.concepts


@pytest.mark.parametrize("suffix", sorted(_BROKEN_LINE))
def test_a_file_pyoxigraph_rejects_fails_the_load_naming_the_line(tmp_path: Path, suffix: str):
    """No second, more lenient parse: the load says the file is broken, and where."""
    path = _write(tmp_path, f"broken{suffix}", _BROKEN[suffix])

    with pytest.raises(ValueError) as caught:
        store.load(path)

    assert f"line {_BROKEN_LINE[suffix]}" in store.format_parse_error(caught.value, path)


def test_a_broken_rdfxml_file_fails_the_load(tmp_path: Path):
    path = _write(tmp_path, "broken.rdf", _BROKEN[".rdf"])

    with pytest.raises(ValueError, match="ill-formed"):
        store.load(path)


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("a.jsonld", _JSONLD),
        ("a.json", _JSONLD),
        ("a.n3", _N3),
        ("doctype.rdf", _XML_WITH_DOCTYPE),
    ],
)
def test_a_format_pyoxigraph_cannot_read_still_loads_through_rdflib(tmp_path: Path, name, text):
    taxonomy = store.load(_write(tmp_path, name, text))

    assert _TENT in taxonomy.concepts


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("turtle-named-rdf.rdf", _TTL),
        ("xml-named-ttl.ttl", _XML),
        ("jsonld-named-ttl.ttl", _JSONLD),
    ],
)
def test_a_file_whose_extension_names_another_format_still_loads(tmp_path: Path, name, text):
    """The extension is a hint: what the file starts with settles it when the hint is wrong."""
    taxonomy = store.load(_write(tmp_path, name, text))

    assert _TENT in taxonomy.concepts


@pytest.mark.usefixtures("no_rdflib_parse")
def test_a_wrongly_named_native_file_is_still_not_read_by_rdflib(tmp_path: Path):
    """Retrying under the right format is still pyoxigraph's work."""
    taxonomy = store.load(_write(tmp_path, "xml-named-ttl.ttl", _XML))

    assert _TENT in taxonomy.concepts


def test_native_index_declines_only_what_it_cannot_read(tmp_path: Path):
    """None means "another reader's file"; a broken file of its own kind is an error, not None."""
    assert store._native_index("json-ld", _write(tmp_path, "a.jsonld", _JSONLD)) is None
    assert store._native_index("xml", _write(tmp_path, "d.rdf", _XML_WITH_DOCTYPE)) is None
    assert store._native_index("turtle", _write(tmp_path, "a.ttl", _TTL)) is not None
    with pytest.raises(ValueError, match=f"line {_BROKEN_LINE['.ttl']}"):
        store._native_index("turtle", _write(tmp_path, "b.ttl", _BROKEN[".ttl"]))


def test_bytes_pyoxigraph_rejects_are_reported_not_reparsed():
    """The SPARQL endpoint hands over the response body; a broken one is "not RDF"."""
    with pytest.raises(ValueError, match=f"line {_BROKEN_LINE['.ttl']}"):
        store.taxonomy_from_bytes(_BROKEN[".ttl"].encode(_UTF8))


@pytest.mark.usefixtures("no_rdflib_parse")
def test_bytes_in_a_native_format_are_not_parsed_by_rdflib():
    taxonomy = store.taxonomy_from_bytes(_TTL.encode(_UTF8))

    assert _TENT in taxonomy.concepts


def test_bytes_in_another_format_are_parsed_by_rdflib():
    taxonomy = store.taxonomy_from_bytes(_JSONLD.encode(_UTF8), "json-ld")

    assert _TENT in taxonomy.concepts


# rdflib accepts both of these (with a warning) and so did every load until the fallback went:
# a second '#', and a space. A file may point at a link like that on purpose, to be flagged.
_LOOSE_IRIS = (
    "@prefix skos: <http://www.w3.org/2004/02/skos/core#> .\n"
    "@prefix gear: <https://example.org/gear#> .\n"
    "gear:Tent a skos:Concept ; skos:related <https://example.org/a#b#c>, <https://example.org/has space> .\n"
)


@pytest.mark.usefixtures("no_rdflib_parse")
def test_an_iri_with_a_character_the_standard_forbids_still_loads_natively_regression(
    tmp_path: Path,
):
    """Root cause: pyoxigraph validates IRIs unless told not to, and rdflib never did, so a file
    with a link such as `<https://example.org/a#b#c>` opened only because the fallback took it."""
    taxonomy = store.load(_write(tmp_path, "loose.ttl", _LOOSE_IRIS))

    assert _TENT in taxonomy.concepts
    assert sorted(taxonomy.concepts[_TENT].related) == [
        "https://example.org/a#b#c",
        "https://example.org/has space",
    ]


def test_the_stream_reader_raises_on_bytes_it_rejects():
    with pytest.raises(ValueError, match=f"line {_BROKEN_LINE['.ttl']}"):
        store._graph_io._native_index_from_stream(
            io.BytesIO(_BROKEN[".ttl"].encode(_UTF8)), "TURTLE"
        )
