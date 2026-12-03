"""Low-level RDF-graph parsing and indexing.

Two parallel paths build the same ``_Index`` (subject → [(predicate, object)],
rdf:type → [subjects], URIs implied to be classes): a fast native path via
pyoxigraph (:func:`_native_index`) and a generic rdflib-graph walk
(:func:`_graph_index`), used when pyoxigraph is unavailable or unmapped for the
format. :func:`_parse_graph`/:func:`_parse_into` build a plain rdflib Graph for
callers (e.g. format conversion) that need one directly."""

from __future__ import annotations

from pathlib import Path
from typing import IO

from rdflib import RDF, BNode, Dataset, Graph, Literal, Namespace, URIRef
from rdflib.namespace import RDFS, XSD
from rdflib.term import Node

from ._format import _SNIFF_BYTES, _detect_format, _sniff_format

_Index = tuple[dict[str, list[tuple[Node, Node]]], dict[str, list[str]], set[str]]
_Iris = dict[
    str, URIRef
]  # the URIRef already made for an IRI, so each distinct IRI is built once per parse
_OX_FORMATS = {"turtle": "TURTLE", "nt": "N_TRIPLES", "xml": "RDF_XML"}
_DATASET_FORMATS = {"trig"}


class NativeParseError(ValueError):
    """pyoxigraph rejected the bytes it was given; the message is its own, the line included."""


_XSD_STRING = str(XSD.string)
_RDF_TYPE = str(RDF.type)
# The only predicates whose terms imply a class; read once, since asking the namespace for them on every triple
# of a million-triple graph costs more than the parser does.
_CLASS_REF_PREDICATES = frozenset({str(RDFS.subClassOf), str(RDFS.domain), str(RDFS.range)})


def _parse_into(fmt: str, path: Path) -> Graph:
    """Parse *path* as *fmt* into a single Graph. Dataset formats (TriG) are read into a
    Dataset and every graph — named + default — merged, since ster models one flat graph."""
    if fmt in _DATASET_FORMATS:
        ds = Dataset()
        ds.parse(str(path), format=fmt)
        g = Graph()
        for s, p, o, _ctx in ds.quads((None, None, None, None)):
            g.add((s, p, o))
        return g

    g = Graph()
    g.parse(str(path), format=fmt)
    return g


def _ox_term(term: object) -> Node:
    """Convert one pyoxigraph term to its rdflib equivalent."""
    kind = type(term).__name__
    value = term.value  # type: ignore[attr-defined]
    if kind == "NamedNode":
        return URIRef(value)
    if kind == "BlankNode":
        return BNode(value)
    # A language-tagged literal also reports rdf:langString as its datatype;
    # rdflib refuses both at once, so the language tag wins.
    if lang := getattr(term, "language", None):
        return Literal(value, lang=lang)
    datatype = getattr(term, "datatype", None)
    # xsd:string is dropped to match rdflib's own parser. RDF 1.1 defines a plain
    # literal *as* an xsd:string, so pyoxigraph reports the datatype on every
    # string while rdflib preserves only what the file wrote. Left alone, the
    # same document round-trips differently depending on which parser read it.
    if datatype is not None and datatype.value == _XSD_STRING:
        return Literal(value)
    return Literal(value, datatype=URIRef(datatype.value) if datatype else None)


def _node(term: object, iris: _Iris) -> Node:
    """*term* as an rdflib node, an IRI built once however often the graph says it (predicates and types repeat)."""
    if type(term).__name__ != "NamedNode":
        return _ox_term(term)
    value = term.value  # type: ignore[attr-defined]
    node = iris.get(value)
    if node is None:
        node = iris[value] = URIRef(value)
    return node


def _xmlns_prefixes(path: Path) -> dict[str, str] | None:
    """Prefix bindings declared in an RDF/XML document, or None if unsafe to read.

    pyoxigraph's RDF/XML parser does not report xmlns declarations, so they are
    read with expat, which streams the document without building a tree — on a
    32MB file that costs 0.9s against 8.1s for a full rdflib parse.

    Entity-expansion attacks ("billion laughs") need a DTD to declare the
    entities, so a document carrying one is refused outright and the caller falls
    back to rdflib rather than this reader seeing it. A DOCTYPE is only legal
    before the root element, so the head of the file is the whole search space.
    """
    import xml.etree.ElementTree as ET  # noqa: PLC0415

    try:
        if b"<!DOCTYPE" in path.read_bytes()[:_SNIFF_BYTES]:
            return None
    except OSError:
        return None

    found: dict[str, str] = {}
    try:
        # No DTD, so entity expansion cannot be triggered; external entities are
        # not resolved by ElementTree in any case.
        for _event, (prefix, uri) in ET.iterparse(str(path), events=("start-ns",)):  # noqa: S314
            found.setdefault(prefix, uri)
    except ET.ParseError:
        return None
    return found


def _bindings_graph(prefixes: dict[str, str]) -> Graph:
    """An empty Graph carrying *prefixes*, for :func:`_capture_namespaces`.

    Replaying them through rdflib's namespace manager keeps its disambiguation —
    a file binding ``geo:`` to wgs84 becomes ``geo1`` because rdflib reserves
    ``geo`` for GeoSPARQL — so the native path reports exactly what rdflib would.
    """
    g = Graph()
    for prefix, uri in prefixes.items():
        g.namespace_manager.bind(prefix, Namespace(uri), replace=False)
    return g


def _native_index_from_stream(
    stream: IO[bytes],
    ox_format: str,
    base_iri: str | None = None,
    triples: list[tuple[Node, Node, Node]] | None = None,
) -> tuple[_Index, dict[str, str]]:
    """Parse *stream* in Rust into ster's index and the prefixes it declared.

    *base_iri* is what a relative IRI is resolved against, as rdflib resolves it
    against the file; without one the Rust parser rejects such a file outright.

    *triples*, when given, receives every statement of the stream as rdflib terms, in file order. That is
    what lets the residue be measured against the one parse this makes, not against a second one.

    Bytes the parser rejects raise :class:`NativeParseError`: there is no second, more lenient parse
    behind it. Shared by the file path and by anything that holds the bytes already (a SPARQL
    endpoint's response).
    """
    import pyoxigraph  # noqa: PLC0415

    index: dict[str, list[tuple[Node, Node]]] = {}
    subjects_by_type: dict[str, list[str]] = {}
    class_refs: set[str] = set()
    iris: _Iris = {}
    try:
        # lenient: rdflib never validated an IRI, and a file may carry one a standard forbids (a
        # second '#', a space) on purpose, to have it flagged. Syntax is still checked.
        parser = pyoxigraph.parse(
            stream,
            format=getattr(pyoxigraph.RdfFormat, ox_format),
            base_iri=base_iri,
            lenient=True,
        )
        for quad in parser:
            _index_quad(quad, index, subjects_by_type, class_refs, iris)
            if triples is not None:
                triples.append(_triple_of(quad, iris))
        prefixes = dict(parser.prefixes)
    except SyntaxError as exc:
        raise NativeParseError(str(exc)) from exc
    return (index, subjects_by_type, class_refs), prefixes


def _triple_of(quad: object, iris: _Iris) -> tuple[Node, Node, Node]:
    """One pyoxigraph quad as an rdflib triple, its IRIs shared with the rest of the parse."""
    return (
        _node(quad.subject, iris),  # type: ignore[attr-defined]
        _node(quad.predicate, iris),  # type: ignore[attr-defined]
        _node(quad.object, iris),  # type: ignore[attr-defined]
    )


def _read_as(
    fmt: str, path: Path, triples: list[tuple[Node, Node, Node]] | None
) -> tuple[_Index, Graph] | None:
    """*path* read in Rust as *fmt*; None when *fmt* is not one pyoxigraph reads, or the file is another reader's."""
    ox_format = _OX_FORMATS.get(fmt)
    if ox_format is None:
        return None
    with path.open("rb") as handle:
        indexed, prefixes = _native_index_from_stream(
            handle, ox_format, path.absolute().as_uri(), triples
        )
    if fmt == "xml":
        # Losing the bindings would silently change what ster round-trips, so a header that cannot
        # be read safely (a DOCTYPE) leaves the file to rdflib.
        if (xml_prefixes := _xmlns_prefixes(path)) is None:
            return None
        prefixes = xml_prefixes
    return indexed, _bindings_graph(prefixes)


def _native_index(
    fmt: str, path: Path, triples: list[tuple[Node, Node, Node]] | None = None
) -> tuple[_Index, Graph] | None:
    """Parse *path* in Rust into ster's index, or None when the file is another reader's.

    *triples* is filled as :func:`_native_index_from_stream` fills it.

    None is decided by the format alone — JSON-LD, N3 and TriG, or RDF/XML carrying a DOCTYPE —
    and sends the file to rdflib. A file of a format pyoxigraph reads that it rejects is an
    error, unless its first bytes show it is in another format than its extension says: it is then
    read again as that one.
    """
    try:
        return _read_as(fmt, path, triples)
    except NativeParseError:
        sniffed = _sniff_format(path)
        if sniffed is None or sniffed == fmt:
            raise
        if triples is not None:
            triples.clear()  # what the failed attempt gathered is not this file's statements
        return _read_as(sniffed, path, triples)


def _index_quad(
    quad: object,
    index: dict[str, list[tuple[Node, Node]]],
    subjects_by_type: dict[str, list[str]],
    class_refs: set[str],
    iris: _Iris | None = None,
) -> None:
    """Fold one pyoxigraph quad into the index, mirroring :func:`_graph_index`.

    *iris* is shared by the quads of one parse so that an IRI is built once; without it each quad builds its own.
    """
    known = {} if iris is None else iris
    subject, predicate, obj = quad.subject, quad.predicate, quad.object  # type: ignore[attr-defined]
    p = _node(predicate, known)
    o = _node(obj, known)
    if predicate.value in _CLASS_REF_PREDICATES:  # type: ignore[attr-defined]
        _note_class_ref(class_refs, p, _node(subject, known), o)
    if type(subject).__name__ != "NamedNode":
        return
    uri = subject.value  # type: ignore[attr-defined]
    index.setdefault(uri, []).append((p, o))
    if predicate.value == _RDF_TYPE:  # type: ignore[attr-defined]
        subjects_by_type.setdefault(str(o), []).append(uri)


def _note_class_ref(refs: set[str], p: Node, s: Node, o: Node) -> None:
    """Record URIs that a schema predicate implies are classes.

    Collected while indexing so the caller never needs to re-scan the graph, and
    so blank-node subjects (which the index skips) still contribute their objects.
    """
    if p == RDFS.subClassOf:
        if isinstance(s, URIRef):
            refs.add(str(s))
        if isinstance(o, URIRef):
            refs.add(str(o))
    elif p in (RDFS.domain, RDFS.range) and isinstance(o, URIRef):
        refs.add(str(o))


def _graph_index(g: Graph) -> _Index:
    index: dict[str, list[tuple[Node, Node]]] = {}
    subjects_by_type: dict[str, list[str]] = {}
    class_refs: set[str] = set()
    for s, p, o in g:
        _note_class_ref(class_refs, p, s, o)
        if isinstance(s, URIRef):
            subject = str(s)
            index.setdefault(subject, []).append((p, o))
            if p == RDF.type:
                subjects_by_type.setdefault(str(o), []).append(subject)
    return index, subjects_by_type, class_refs


def _parse_graph(path: Path) -> Graph:
    """Parse *path* into a Graph, falling back to sniffed format if extension-based parse fails."""
    fmt = _detect_format(path)
    try:
        return _parse_into(fmt, path)
    except Exception as exc:
        sniffed = _sniff_format(path)
        if sniffed and sniffed != fmt:
            return _parse_into(sniffed, path)
        raise exc
