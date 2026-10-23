"""What a live endpoint holds, learnt by asking for names, never for counts.

The graph stays at the endpoint, so its vocabulary cannot be walked, and counting it is the heaviest thing one can
ask a store. What an agent needs to write a query is which types hold data, how those types are linked, and what an
instance looks like: three kinds of small, bounded question, each with a single condition (a store that answers a
lone pattern in a second can take a minute over a join of two). The links are not read off the instances (the
predicates an instance carries are the slowest question there is, and timed out for every type on the store this
was measured on) but off the object properties the ontology declares, with their domain and their range; the rest
of what a type carries is asked for, one type at a time, when the agent knows which type it wants. What could not
be read is told, never turned into an empty list. The answer is remembered for a while: the endpoint is somebody
else's server.
"""

from __future__ import annotations

import re
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, field

from . import sparql_endpoint as endpoint
from .live_breaker import EndpointOverloaded
from .live_source import LIVE_TIMEOUT_S, ask
from .sparql_endpoint import EndpointSource

TERM_CAP = 200  # types asked for; an agent is shown far fewer
LINK_COLUMNS = 3  # the property, its domain, its range
LINK_CAP = 500  # object properties asked for, with their domain and range
PROBED_TYPES = 8  # how many types are asked for an example subject
PROBE_WORKERS = 4  # how many of those questions are in flight at once
FIRST_CALL_BUDGET_S = (
    25.0  # how long a first call waits for the reading; it goes on after, and the next call has it
)
LIFETIME_S = 600.0  # how long names are trusted; a live graph moves, a vocabulary barely does
LINKS_PART = "the object properties"
CLASSES_PART = "the classes"
HEADER_PART = "the ontology header"
SCHEMES_PART = "the concept schemes"
SCHEME_CAP = 50
HEADER_CAP = 1  # the first declared ontology is the one told
LABELS_PART = "the label predicates"
LABEL_PROBE_S = (
    10.0  # a predicate nobody uses may cost a scan of the store: it is not waited for a minute
)
PARTS = (
    "the types",
    HEADER_PART,
    SCHEMES_PART,
    CLASSES_PART,
    LINKS_PART,
    LABELS_PART,
)  # what is asked, in order
CLASS_CAP = 500  # classes asked for, each kind (OWL, RDFS) on its own

_IRI = re.compile(
    r"[A-Za-z][A-Za-z0-9+.-]*:[^\s<>\"{}|\\^`]*"
)  # an absolute IRI, writable as <iri>; not a blank node
_TYPES = f"SELECT DISTINCT ?t WHERE {{ ?s a ?t }} LIMIT {TERM_CAP}"


@dataclass(frozen=True)
class Link:
    """An object property and where it goes: from the instances of *domain* to those of *range*."""

    predicate: str
    domain: str
    range: str


@dataclass(frozen=True)
class Declared:
    """The names the endpoint declares for itself; each is None, not empty, when it could not be read."""

    predicates: list[str] | None = field(default_factory=list)  # the object properties
    classes: list[str] | None = field(default_factory=list)
    schemes: list[str] | None = field(default_factory=list)
    ontology: str | None = (
        None  # the first declared ontology; None when none is, or it could not be read
    )


@dataclass(frozen=True)
class LiveFacts:
    """The names a live endpoint gave, in the order it gave them, and what it could not be asked."""

    types: list[str]
    declared: Declared = field(default_factory=Declared)
    label_predicates: list[str] = field(
        default_factory=list
    )  # those of the standard ones a subject carries
    links: list[Link] = field(default_factory=list)
    examples: dict[str, str] = field(default_factory=dict)
    not_read: list[tuple[str, str]] = field(default_factory=list)
    prefixes: dict[str, str] = field(
        default_factory=dict
    )  # those the endpoint keeps: asked, never required

    @property
    def predicates(self) -> list[str] | None:
        return self.declared.predicates

    @property
    def classes(self) -> list[str] | None:
        return self.declared.classes

    @property
    def schemes(self) -> list[str] | None:
        return self.declared.schemes

    @property
    def ontology(self) -> str | None:
        return self.declared.ontology

    @property
    def read(self) -> list[str]:
        """The parts that answered, in the order they are asked."""
        unread = {part for part, _reason in self.not_read}
        return [part for part in PARTS if part not in unread]


_MEMORY: dict[tuple[str, str | None], tuple[float, LiveFacts]] = {}


def _now() -> float:
    return time.monotonic()


_FLIGHTS: dict[tuple[str, str | None], Future[LiveFacts]] = {}
_FLIGHTS_LOCK = threading.Lock()
_READERS = ThreadPoolExecutor(max_workers=PROBE_WORKERS, thread_name_prefix="ster-live-names")


class StillReading(endpoint.EndpointError):
    """The endpoint is still being read for the first time, and the wait given to this call ran out.

    Not a failure of the endpoint: the reading goes on, and a later call has its result.
    """


def forget_all() -> None:
    """Drop everything remembered (for tests, and for a session that changes endpoint)."""
    _MEMORY.clear()
    with _FLIGHTS_LOCK:
        _FLIGHTS.clear()


def _key(source: EndpointSource) -> tuple[str, str | None]:
    return (source.url, source.login)


def known(source: EndpointSource) -> LiveFacts | None:
    """The names remembered for *source* if they are still fresh; never asks the endpoint."""
    remembered = _MEMORY.get(_key(source))
    if remembered is None or _now() - remembered[0] >= LIFETIME_S:
        return None
    return remembered[1]


def facts_of(source: EndpointSource, budget: float | None = None) -> LiveFacts:
    """The names of *source*, asked for at most once per :data:`LIFETIME_S`, and by one reading at a time.

    A call waits *budget* seconds (:data:`FIRST_CALL_BUDGET_S` by default) for a reading that has to be made; past
    that it raises :class:`StillReading`, and the reading goes on for the next call. Raises
    :class:`~ster.sparql_endpoint.EndpointError` when the endpoint cannot list its types: without them nothing
    can be said. Whatever else it cannot answer is told in the result.
    """
    remembered = known(source)
    if remembered is not None:
        return remembered
    wait = FIRST_CALL_BUDGET_S if budget is None else budget
    try:
        return _reading(source).result(timeout=wait)
    except FutureTimeout:
        raise StillReading(
            f"{source.shown} is still being read for the first time (waited {wait:g} s); "
            "ask again in a little while."
        ) from None


def _reading(source: EndpointSource) -> Future[LiveFacts]:
    """The reading of *source* under way, started when there is none: concurrent callers share it."""
    with _FLIGHTS_LOCK:
        flight = _FLIGHTS.get(_key(source))
        if flight is None:
            flight = _READERS.submit(_read_and_remember, source)
            _FLIGHTS[_key(source)] = flight
        return flight


def _read_and_remember(source: EndpointSource) -> LiveFacts:
    try:
        facts = _described(source, _domain_first(_names(source, _TYPES)))
        _MEMORY[_key(source)] = (_now(), facts)
        return facts
    finally:  # a failed reading is not remembered: the next call asks again
        with _FLIGHTS_LOCK:
            _FLIGHTS.pop(_key(source), None)


def _described(source: EndpointSource, types: list[str]) -> LiveFacts:
    """*types* with what else is asked together: the header, the schemes, the classes, the object properties,
    and an example subject of the first types. Each part that cannot be had is named, never turned into a list."""
    asked = _own_types(types)
    with ThreadPoolExecutor(max_workers=PROBE_WORKERS) as pool:
        header = pool.submit(_header, source)
        schemes = pool.submit(_schemes, source)
        classes = pool.submit(_classes, source)
        links = pool.submit(_links, source)
        examples = list(pool.map(lambda each: _example_of(source, each), asked))
        probes = list(pool.map(lambda each: _carries_labels(source, each), label_terms()))
        kept = pool.submit(endpoint.namespaces, source)
    header_names, header_reason = header.result()
    scheme_names, schemes_reason = schemes.result()
    class_names, classes_reason = classes.result()
    links_found, links_reason = links.result()
    unread = {
        part: reason
        for part, reason in (
            (HEADER_PART, header_reason),
            (SCHEMES_PART, schemes_reason),
            (CLASSES_PART, classes_reason),
            (LINKS_PART, links_reason),
            (LABELS_PART, next((reason for _term, _found, reason in probes if reason), "")),
        )
        if reason
    }
    return LiveFacts(
        types=types,
        declared=Declared(
            predicates=None
            if links_reason
            else list(dict.fromkeys(link.predicate for link in links_found)),
            classes=None if classes_reason else class_names,
            schemes=None if schemes_reason else scheme_names,
            ontology=None if header_reason else next(iter(header_names), None),
        ),
        label_predicates=[term for term, found, _reason in probes if found],
        links=[] if links_reason else links_found,
        examples={each: found for each, found in zip(asked, examples, strict=True) if found},
        not_read=list(unread.items()),
        prefixes=kept.result(),
    )


def failure(exc: endpoint.EndpointError) -> dict[str, str]:
    """The answer an agent is given when the endpoint cannot be asked, or is still being read."""
    if isinstance(exc, StillReading):
        code = "loading"
    elif isinstance(exc, EndpointOverloaded):
        code = "endpoint_overloaded"
    else:
        code = "endpoint_error"
    return {"error": code, "message": str(exc)}


def _names(source: EndpointSource, text: str) -> list[str]:
    answer = ask(source, text, LIVE_TIMEOUT_S)
    return [row[0] for row in answer.rows if row and row[0]]


def is_meta(each: str) -> bool:
    from rdflib.namespace import OWL, RDF, RDFS, XSD  # noqa: PLC0415

    return each.startswith(tuple(str(namespace) for namespace in (RDF, RDFS, OWL, XSD)))


def _domain_first(types: list[str]) -> list[str]:
    """*types* with those of the reader's domain before the meta-vocabularies, each group in the order given.

    An endpoint that infers its own schema lists ``rdf:Property``, ``owl:Class``, ``rdfs:Datatype`` and the like
    among its first types; they say nothing about the domain, which is what an agent queries.
    """
    return [t for t in types if not is_meta(t)] + [t for t in types if is_meta(t)]


def _own_types(types: list[str]) -> list[str]:
    """The types worth an example: absolute IRIs, those of the domain, the meta ones only when nothing else is named."""
    asked = [t for t in types if _IRI.fullmatch(t)]
    return ([t for t in asked if not is_meta(t)] or asked)[:PROBED_TYPES]


def _example_of(source: EndpointSource, each: str) -> str | None:
    """One subject of the type *each*; none when that cannot be asked, which the others do not suffer from."""
    try:
        return next(iter(_names(source, f"SELECT ?s WHERE {{ ?s a <{each}> }} LIMIT 1")), None)
    except endpoint.EndpointError:
        return None


def _links(source: EndpointSource) -> tuple[list[Link], str]:
    """The object properties with their domain and range, or why they could not be had.

    One pattern with its two attributes on the same subject, the only join a store has been seen to answer at
    once; a domain or a range that is not an IRI (a union of classes) leaves its property out.
    """
    from rdflib.namespace import RDFS  # noqa: PLC0415

    text = f"SELECT ?p ?d ?r WHERE {{ ?p <{RDFS.domain}> ?d ; <{RDFS.range}> ?r }} LIMIT {LINK_CAP}"
    try:
        answer = ask(source, text, LIVE_TIMEOUT_S)
    except endpoint.EndpointError as exc:
        return [], str(exc)
    rows = [
        row
        for row in answer.rows
        if len(row) == LINK_COLUMNS and all(_IRI.fullmatch(c) for c in row)
    ]
    return [Link(*row) for row in rows], ""


def _of_kind(
    source: EndpointSource, variable: str, kinds: tuple[object, ...], cap: int
) -> tuple[list[str], str]:
    """The IRIs declared to be of each of *kinds*, each kind asked on its own, or why they could not be had."""
    found: dict[str, None] = {}
    for kind in kinds:
        try:
            found.update(
                dict.fromkeys(
                    _names(
                        source, f"SELECT ?{variable} WHERE {{ ?{variable} a <{kind}> }} LIMIT {cap}"
                    )
                )
            )
        except endpoint.EndpointError as exc:
            return [], str(exc)
    return [each for each in found if _IRI.fullmatch(each)], ""


def _classes(source: EndpointSource) -> tuple[list[str], str]:
    from rdflib.namespace import OWL, RDFS  # noqa: PLC0415

    return _of_kind(source, "c", (OWL.Class, RDFS.Class), CLASS_CAP)


def _header(source: EndpointSource) -> tuple[list[str], str]:
    from rdflib.namespace import OWL  # noqa: PLC0415

    return _of_kind(source, "o", (OWL.Ontology,), HEADER_CAP)


def _schemes(source: EndpointSource) -> tuple[list[str], str]:
    from rdflib.namespace import SKOS  # noqa: PLC0415

    return _of_kind(source, "scheme", (SKOS.ConceptScheme,), SCHEME_CAP)


def label_terms() -> list[str]:
    """The predicates a graph is likely to carry its labels with, the most specific first (taken from rdflib)."""
    from rdflib.namespace import DC, DCTERMS, RDFS, SKOS  # noqa: PLC0415

    return [
        str(term) for term in (SKOS.prefLabel, RDFS.label, DCTERMS.title, DC.title, SKOS.altLabel)
    ]


def _carries_labels(source: EndpointSource, term: str) -> tuple[str, bool, str]:
    """Whether some subject carries *term*, with one pattern and a limit of one; the reason when it cannot be told.

    A predicate nobody uses is told apart from one that could not be asked about: only the first is an answer.
    """
    try:
        found = ask(source, f"SELECT ?s WHERE {{ ?s <{term}> [] }} LIMIT 1", LABEL_PROBE_S)
    except endpoint.EndpointError as exc:
        return term, False, str(exc)
    return term, bool(found.rows), ""
