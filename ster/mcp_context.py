"""Read-only context assembly for the MCP server.

Pure functions over a :class:`~ster.model.Taxonomy` that return plain,
JSON-ready dicts — what an agent needs to answer "what is this ontology, what
am I looking at, and what does it contain?".

Deliberately free of any MCP/protocol import: the protocol lives in
``ster/mcp_server.py``, so everything here is testable without a transport and
without the SDK. Nothing in this module mutates the taxonomy.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Final, TypedDict, Unpack

from .graph_source import Answer, GraphSource, live_endpoint_of, source_of
from .model import Taxonomy, is_builtin_uri
from .query_shaping import Window, paged
from .query_trace.layout import trace_root
from .single_flight import single_flight
from .sparql_run import Failure, SparqlRun, exception_details
from .viz_offers import links_for
from .viz_registry import VizRegistry

# Entity kinds, in the order a URI is looked up. A dispatch table rather than an
# if/elif chain so adding a kind is one row.
_KINDS: tuple[tuple[str, str], ...] = (
    ("concept", "concepts"),
    ("class", "owl_classes"),
    ("individual", "owl_individuals"),
    ("property", "owl_properties"),
    ("scheme", "schemes"),
)

# Each model class spells its display label differently.
_LABELLERS = {
    "concept": lambda obj, lang: obj.pref_label(lang),
    "class": lambda obj, lang: obj.label(lang),
    "individual": lambda obj, lang: obj.label(lang),
    "property": lambda obj, lang: obj.label(lang),
    "scheme": lambda obj, lang: obj.title(lang),
}

# SPARQL forms that would modify the store. The server is read-only, so these
# are refused before the query ever reaches rdflib.
_WRITE_KEYWORDS = (
    "insert",
    "delete",
    "drop",
    "clear",
    "load",
    "create",
    "add",
    "move",
    "copy",
)


def kind_of(taxonomy: Taxonomy, uri: str) -> str | None:
    """The entity kind for *uri*, or None when the URI is not in the taxonomy."""
    for kind, attr in _KINDS:
        if uri in getattr(taxonomy, attr):
            return kind
    return None


def _obj(taxonomy: Taxonomy, uri: str, kind: str) -> Any:
    attr = next(a for k, a in _KINDS if k == kind)
    return getattr(taxonomy, attr)[uri]


def label_of(taxonomy: Taxonomy, uri: str, lang: str = "en") -> str:
    """Display label for *uri*, falling back to its local name."""
    kind = kind_of(taxonomy, uri)
    if kind is None:
        return uri.rsplit("#", 1)[-1].rsplit("/", 1)[-1]
    return _LABELLERS[kind](_obj(taxonomy, uri, kind), lang)


def _ref(taxonomy: Taxonomy, uri: str, lang: str) -> dict[str, str]:
    """A compact {uri, label} pointer — how neighbours are reported."""
    return {"uri": uri, "label": label_of(taxonomy, uri, lang)}


def parents_of(taxonomy: Taxonomy, uri: str, kind: str) -> list[str]:
    """Broader concepts (SKOS) or superclasses (OWL); built-ins excluded."""
    if kind == "concept":
        return list(taxonomy.concepts[uri].broader)
    if kind == "class":
        return [p for p in taxonomy.owl_classes[uri].sub_class_of if not is_builtin_uri(p)]
    return []


def children_of(taxonomy: Taxonomy, uri: str, kind: str) -> list[str]:
    """Narrower concepts (SKOS) or direct subclasses (OWL)."""
    if kind == "concept":
        return list(taxonomy.concepts[uri].narrower)
    if kind == "class":
        return [u for u, cls in taxonomy.owl_classes.items() if uri in cls.sub_class_of]
    return []


def _texts(items: list[Any], lang: str) -> list[str]:
    """Values of Label/Definition entries, preferring *lang* but never empty-handed."""
    preferred = [i.value for i in items if i.lang == lang and i.value]
    return preferred or [i.value for i in items if i.value]


def _descriptions(obj: Any, lang: str) -> list[str]:
    """skos:definition or rdfs:comment text, whichever the entity carries."""
    return _texts(getattr(obj, "definitions", None) or getattr(obj, "comments", []) or [], lang)


def entity(taxonomy: Taxonomy, uri: str, lang: str = "en") -> dict[str, Any]:
    """Full detail for one *uri*.

    Unknown URIs return an ``error`` payload rather than raising — an agent
    guessing a URI should get a usable answer, not a protocol-level failure.
    """
    kind = kind_of(taxonomy, uri)
    if kind is None:
        return {"error": "unknown_uri", "uri": uri}
    obj = _obj(taxonomy, uri, kind)
    return {
        "uri": uri,
        "kind": kind,
        "label": _LABELLERS[kind](obj, lang),
        "labels": _texts(getattr(obj, "labels", []), lang),
        "descriptions": _descriptions(obj, lang),
        "parents": [_ref(taxonomy, p, lang) for p in parents_of(taxonomy, uri, kind)],
        "children": [_ref(taxonomy, c, lang) for c in children_of(taxonomy, uri, kind)],
        "types": list(getattr(obj, "types", [])),
    }


_LINKS: Final = "links"  # the section of a vocabulary that says how the types are linked
_ATTRIBUTES: Final = "attributes"  # the section that says what literal values the types carry


def overview(taxonomy: Taxonomy, lang: str = "en") -> dict[str, Any]:
    """Orientation: what this graph is and how much of each thing it holds.

    Read from the store SPARQL runs against, so a figure here is the one a query returns.
    """
    from .graph_overview import graph_overview  # noqa: PLC0415

    return graph_overview(taxonomy, lang)


def search(
    taxonomy: Taxonomy, query: str, limit: int = 20, lang: str = "en"
) -> list[dict[str, str]]:
    """Case-insensitive label substring search across every entity kind."""
    needle = query.strip().lower()
    if not needle:
        return []
    hits: list[dict[str, str]] = []
    for kind, attr in _KINDS:
        for uri in getattr(taxonomy, attr):
            label = _LABELLERS[kind](_obj(taxonomy, uri, kind), lang)
            if needle in label.lower() or needle in uri.lower():
                hits.append({"uri": uri, "label": label, "kind": kind})
                if len(hits) >= limit:
                    return hits
    return hits


# ── Vocabulary probe ─────────────────────────────────────────────────────────
#
# What an agent must know before it can write a query that returns anything:
# which predicate carries a label here, how the hierarchy is asserted, and which
# language tags exist. Guessing any of these is the usual cause of an empty
# result, so ster answers them from the file instead of leaving them to chance.


@lru_cache(maxsize=1)
def _terms() -> dict[str, tuple[str, ...]]:
    """The W3C term URIs the probe looks for, taken from rdflib.

    Sourced from rdflib rather than spelled out here so there is one definition
    of each namespace and no chance of a typo in a literal. Lazy for the same
    reason as run_sparql: importing rdflib is slow and the TUI must not pay for
    it just to start.

    Label and hierarchy terms are ordered most-specific first; only those the
    file actually uses are reported.
    """
    from rdflib.namespace import DC, DCTERMS, OWL, RDFS, SKOS  # noqa: PLC0415

    return {
        "label": (
            str(SKOS.prefLabel),
            str(RDFS.label),
            str(DCTERMS.title),
            str(DC.title),
            str(SKOS.altLabel),
        ),
        "hierarchy": (
            str(SKOS.broader),
            str(SKOS.narrower),
            str(RDFS.subClassOf),
            str(RDFS.subPropertyOf),
        ),
        "concept_types": (str(SKOS.Concept),),
        "class_types": (str(OWL.Class), str(RDFS.Class)),
    }


def _shape_of(type_uris: set[str]) -> str:
    """Whether this file is a SKOS taxonomy, an OWL ontology, or both.

    Decides `skos:broader` vs `rdfs:subClassOf` for the agent — the second most
    common cause of a query that parses fine and returns nothing.
    """
    terms = _terms()
    has_concepts = any(t in type_uris for t in terms["concept_types"])
    has_classes = any(t in type_uris for t in terms["class_types"])
    if has_concepts and has_classes:
        return "mixed"
    if has_concepts:
        return "skos"
    if has_classes:
        return "owl"
    return "unknown"


def _ranked(uris: Any, normalize: Any) -> list[dict[str, Any]]:
    """URIs, most relevant first → [{uri, prefixed}]. No counts: the order says what matters, a number is not asked."""
    return [{"uri": str(uri), "prefixed": normalize(uri)} for uri in uris]


def _by_use(counter: Counter) -> list[Any]:
    """The keys of *counter*, most used first: counting is only a means of ranking, the counts do not leave."""
    return [key for key, _count in counter.most_common()]


def _used_namespaces(prefixes: list[tuple[str, str]], used: set[str]) -> dict[str, str]:
    """Prefix bindings the file actually uses.

    rdflib binds ~30 namespaces into every graph by default; returning them all
    would bury the handful this ontology is written in. Prefix bindings are also
    invisible to SPARQL, so this is the only way an agent can learn them.
    """
    out: dict[str, str] = {}
    for prefix, text in prefixes:
        if any(u.startswith(text) for u in used):
            out[prefix] = text
    return out


def _languages(graph: Any) -> list[str]:
    """Every language tag on a literal, sorted."""
    from rdflib.term import Literal  # noqa: PLC0415

    return sorted(
        {obj.language for obj in graph.objects() if isinstance(obj, Literal) and obj.language}
    )


def vocabulary(taxonomy: Taxonomy) -> dict[str, Any]:
    """The file's real vocabulary — call before composing SPARQL against it.

    Reads the parsed graph rather than the in-memory taxonomy: a query runs
    against the file, so the predicates on disk are the ones that matter.

    Memoised on the taxonomy. The graph underneath was already cached, but
    counting every predicate and type across it costs ~100ms on a 22k-triple
    ontology and both tool descriptions tell an agent to call this *before*
    each query — so the guidance made it a hot path and nothing was holding the
    answer. Same lifetime as the other per-model caches: a reload or a mutation
    builds a new Taxonomy and the count goes with the old one.
    """
    if live_endpoint_of(taxonomy) is not None:
        return _live_vocabulary(
            taxonomy
        )  # remembered for a lifetime of its own, by live_vocabulary
    return single_flight(
        ("vocabulary", id(taxonomy)),
        lambda: getattr(taxonomy, "_ster_vocabulary", None),
        lambda: _remember_vocabulary(taxonomy),
    )


def known_vocabulary(taxonomy: Taxonomy) -> dict[str, Any]:
    """The vocabulary when it costs nothing to give: always for a graph held here, and for a live endpoint only
    once it has been asked for. Shaping a query's answer must not send the endpoint a round of questions."""
    live = live_endpoint_of(taxonomy)
    if live is not None:
        from .live_vocabulary import known  # noqa: PLC0415

        if known(live) is None:
            return {}
    return vocabulary(taxonomy)


def _live_vocabulary(taxonomy: Taxonomy) -> dict[str, Any]:
    """The vocabulary of a session whose graph stays at its endpoint: named there, a failure told as an answer."""
    from .live_vocabulary import failure  # noqa: PLC0415
    from .sparql_endpoint import EndpointError  # noqa: PLC0415

    try:
        return _compute_vocabulary(taxonomy)
    except EndpointError as exc:
        return failure(exc)


def _remember_vocabulary(taxonomy: Taxonomy) -> dict[str, Any]:
    computed = _compute_vocabulary(taxonomy)
    if "error" not in computed:  # an answer that is a failure is not the model's vocabulary
        try:
            taxonomy._ster_vocabulary = computed  # type: ignore[attr-defined]
        except AttributeError:  # a model that refuses attributes — recompute instead
            pass
    return computed


@dataclass(frozen=True)
class _Facts:
    """What a vocabulary is made of, whatever it was counted from."""

    predicates: list[Any] | None  # most relevant first; None when they could not be read
    types: list[Any]
    subjects: set[str]
    languages: list[str]
    prefixes: list[tuple[str, str]]  # (prefix, namespace) bindings available
    normalize: Any  # URI -> prefixed name
    extras: dict[str, Any] = field(default_factory=dict)  # what only some kinds of source can tell


def _is_literal_range(iri: str) -> bool:
    """True when a property whose range is *iri* has a literal for its value (a number, a date, a text)."""
    from rdflib.namespace import RDF, RDFS, XSD  # noqa: PLC0415

    return iri.startswith(str(XSD)) or iri in (str(RDFS.Literal), str(RDF.langString))


def _link_sections(
    triples: list[tuple[str, str, str]], held: set[str], short: Any
) -> dict[str, Any]:
    """The properties with a domain and a range, as ``links`` (to a class) and ``attributes`` (to a literal).

    Those whose domain is a type that holds data come first: a first answer is cut, and the properties of the
    types an agent can query matter more than those of a vocabulary's own declarations.
    """
    ordered = sorted(triples, key=lambda triple: triple[1] not in held)

    def rows(wanted: bool) -> list[dict[str, str]]:
        return [
            {"predicate": short(p), "from": short(d), "to": short(r)}
            for p, d, r in ordered
            if _is_literal_range(r) is wanted
        ]

    return {_LINKS: rows(False), _ATTRIBUTES: rows(True)}


@dataclass
class _Declared:
    """What a file says about its own shape: where each property goes, and the first subject of each type."""

    domains: dict[str, str] = field(default_factory=dict)
    ranges: dict[str, str] = field(default_factory=dict)
    first_of: dict[str, str] = field(default_factory=dict)

    def extras(self, short: Any) -> dict[str, Any]:
        """The ``links``, ``examples`` and ``not_read`` of a vocabulary, written the way a live endpoint's are."""
        from .live_vocabulary import PROBED_TYPES, is_meta  # noqa: PLC0415

        own = [(t, s) for t, s in self.first_of.items() if not is_meta(t)] or list(
            self.first_of.items()
        )
        triples = [(p, d, self.ranges[p]) for p, d in self.domains.items() if p in self.ranges]
        return {
            **_link_sections(triples, {t for t, _s in own[:PROBED_TYPES]}, short),
            "examples": {short(t): s for t, s in own[:PROBED_TYPES]},
            "not_read": [],
        }


def _facts_from_graph(graph: Any) -> _Facts:
    from rdflib.namespace import RDF, RDFS  # noqa: PLC0415

    declared = _Declared()
    for prop, domain in graph.subject_objects(RDFS.domain):
        declared.domains.setdefault(str(prop), str(domain))
    for prop, range_ in graph.subject_objects(RDFS.range):
        declared.ranges.setdefault(str(prop), str(range_))
    for subject, kind in graph.subject_objects(RDF.type):
        declared.first_of.setdefault(str(kind), str(subject))
    short = graph.namespace_manager.normalizeUri
    return _Facts(
        predicates=_by_use(Counter(graph.predicates())),
        types=_by_use(Counter(graph.objects(None, RDF.type))),
        subjects={str(s) for s in graph.subjects()},
        languages=_languages(graph),
        prefixes=[(str(p), str(u)) for p, u in graph.namespaces()],
        normalize=short,
        extras=declared.extras(short),
    )


def _facts_from_store(store: Any, bindings: dict[str, str]) -> _Facts:
    """Count what is in a pyoxigraph store: one pass over it, the way its queries see it."""
    import pyoxigraph as ox  # noqa: PLC0415
    from rdflib import Graph  # noqa: PLC0415
    from rdflib.namespace import RDF, RDFS  # noqa: PLC0415

    rdf_type = str(RDF.type)
    declared = _Declared()
    predicates: Counter = Counter()
    types: Counter = Counter()
    subjects: set[str] = set()
    languages: set[str] = set()
    for quad in store:
        predicate = quad.predicate.value
        predicates[predicate] += 1
        if isinstance(quad.subject, ox.NamedNode):
            subjects.add(quad.subject.value)
        obj = quad.object
        if predicate == rdf_type and isinstance(obj, ox.NamedNode):
            types[obj.value] += 1
            declared.first_of.setdefault(obj.value, quad.subject.value)
        elif isinstance(obj, ox.NamedNode) and predicate == str(RDFS.domain):
            declared.domains.setdefault(quad.subject.value, obj.value)
        elif isinstance(obj, ox.NamedNode) and predicate == str(RDFS.range):
            declared.ranges.setdefault(quad.subject.value, obj.value)
        elif isinstance(obj, ox.Literal) and obj.language:
            languages.add(obj.language)
    names = Graph()  # only for its prefix handling: the default bindings plus the file's own
    for prefix, namespace in bindings.items():
        names.bind(prefix, namespace)
    return _Facts(
        predicates=_by_use(predicates),
        types=_by_use(types),
        subjects=subjects,
        languages=sorted(languages),
        prefixes=[(str(p), str(u)) for p, u in names.namespaces()],
        normalize=names.namespace_manager.normalizeUri,
        extras=declared.extras(names.namespace_manager.normalizeUri),
    )


def _written_by(named: Any) -> list[str]:
    """Every address a live vocabulary writes: its types, classes, predicates, links and examples."""
    links = [each for link in named.links for each in (link.predicate, link.domain, link.range)]
    return [
        *named.types,
        *(named.classes or []),
        *(named.predicates or []),
        *links,
        *named.examples,
    ]


def _facts_from_endpoint(source: Any) -> _Facts:
    """What a live endpoint named for itself; it has no subjects to list, and binds the prefixes it keeps.

    A namespace it keeps no prefix for, and that its names write more than once, is given one chosen here.
    """
    from rdflib import Graph  # noqa: PLC0415

    from .generated_prefixes import generated_prefixes  # noqa: PLC0415
    from .live_vocabulary import facts_of  # noqa: PLC0415

    named = facts_of(source)
    names = Graph()  # only for its prefix handling: the default bindings, then the endpoint's own
    for prefix, namespace in named.prefixes.items():
        names.bind(prefix, namespace, override=True, replace=True)
    written = _written_by(named)
    chosen = generated_prefixes(written, {p: str(u) for p, u in names.namespaces()})
    for prefix, namespace in chosen.items():
        names.bind(prefix, namespace)
    short = names.namespace_manager.normalizeUri
    extras: dict[str, Any] = {
        **_link_sections(
            [(link.predicate, link.domain, link.range) for link in named.links],
            set(named.examples),
            short,
        ),
        "examples": {short(each): subject for each, subject in named.examples.items()},
        "classes": None if named.classes is None else _ranked(named.classes, short),
        "label_predicates": [short(term) for term in named.label_predicates],
        "not_read": [{"part": part, "reason": reason} for part, reason in named.not_read],
    }
    if chosen:
        extras["generated_prefixes"] = chosen
    return _Facts(
        predicates=named.predicates,
        types=named.types,
        subjects=set(written),
        languages=[],  # asking for them is a scan of every literal: a query can ask when it needs one
        prefixes=[(str(p), str(u)) for p, u in names.namespaces()],
        normalize=short,
        extras=extras,
    )


def _vocabulary_facts(taxonomy: Taxonomy) -> _Facts:
    """The facts to report: the files on disk when there are some.

    Deliberately the files, not the model: vocabulary answers "what is in this document" —
    which prefixes it binds, which predicates it actually uses — a question about the text
    on disk. A session with no file is described by what its queries run on: the store a
    snapshot arrived in, else the graph the model makes of itself.
    """
    # Lazy, like run_sparql: rdflib is heavy and the TUI must not pay for it.
    live = live_endpoint_of(taxonomy)
    if live is not None:
        return _facts_from_endpoint(live)
    if taxonomy.file_path is not None:
        from .sparql_query import load_graph_cached  # noqa: PLC0415
        from .store import source_files  # noqa: PLC0415

        return _facts_from_graph(load_graph_cached(source_files(taxonomy)))
    from .store import full_graph_rdflib, query_store_of  # noqa: PLC0415

    store = query_store_of(taxonomy)
    if store is not None:
        return _facts_from_store(store, taxonomy.namespace_bindings)
    return _facts_from_graph(full_graph_rdflib(taxonomy))


def _compute_vocabulary(taxonomy: Taxonomy) -> dict[str, Any]:
    """The uncached walk; see :func:`vocabulary`."""
    facts = _vocabulary_facts(taxonomy)
    predicate_uris = {str(p) for p in facts.predicates or []}
    type_uris = {str(t) for t in facts.types}
    used = predicate_uris | type_uris | facts.subjects
    answer = {
        "shape": _shape_of(type_uris),
        "namespaces": _used_namespaces(facts.prefixes, used),
        "predicates": None
        if facts.predicates is None
        else _ranked(facts.predicates, facts.normalize),
        "label_predicates": [facts.normalize(p) for p in _terms()["label"] if p in predicate_uris],
        "hierarchy_predicates": [
            facts.normalize(p) for p in _terms()["hierarchy"] if p in predicate_uris
        ],
        "types": _ranked(facts.types, facts.normalize),
        "languages": facts.languages,
        **facts.extras,
    }
    if live_endpoint_of(taxonomy) is not None:
        # an endpoint declares rdfs:subClassOf as a property whether or not its classes use it: until the
        # hierarchy is read, naming one would be a guess
        del answer["hierarchy_predicates"]
    return answer


def is_read_only_sparql(query: str) -> bool:
    """False when *query* contains a SPARQL Update form.

    Keyword-based on purpose: the server must refuse writes before rdflib parses
    anything. Matching is word-boundary anchored so a URI or a label containing
    e.g. "created" is not mistaken for a CREATE.
    """
    stripped = re.sub(r"#[^\n]*", " ", query)  # drop comments
    stripped = re.sub(r"[\"'][^\"']*[\"']", " ", stripped)  # drop string literals
    # `[^<>]`, not `[^>]`: with only `>` excluded, an unterminated run of `<`
    # makes every start position rescan to the end of the string before failing,
    # which is quadratic — 40k of them took 1.4s, and this reads a request body.
    # Excluding `<` too lets each attempt fail at the next one, and it is the
    # more accurate rule anyway: a SPARQL IRI cannot contain either bracket.
    stripped = re.sub(r"<[^<>]*>", " ", stripped)  # drop URIs
    return not any(re.search(rf"\b{kw}\b", stripped, flags=re.IGNORECASE) for kw in _WRITE_KEYWORDS)


# How many rows run_sparql hands an agent by default, and the most it may ask
# for. Every row lands in the model's context window: an unbounded SELECT over
# a real export (tens of thousands of rows) floods it, so the agent is given a
# page and told the total instead — enough to see it should aggregate.
SPARQL_ROW_LIMIT: Final = 200
SPARQL_ROW_LIMIT_MAX: Final = 1000
# How long an agent's query may run. A normal query on a real export answers in
# milliseconds; this is a thousand times that, so only a runaway join reaches it,
# and the agent gets an error it can act on instead of a server that hangs.
SPARQL_TIMEOUT_S: Final = 10.0


class PayloadOptions(TypedDict, total=False):
    """How a SPARQL answer is bounded: the row cap, the deadline.

    A parameter object so each new bound lands here, typed and named, rather
    than as one more positional every caller has to place in the right slot.
    """

    limit: int | None
    offset: int | None  # rows to skip before the window, for the next page
    timeout: float | None
    # who is asking, recorded in the query trace (see ster.query_trace)
    agent_session_id: str | None
    agent_question: str | None
    token_usage: dict[str, Any] | None
    agent_session_question: str | None
    agent: dict[str, str] | None  # which agent and model asked, see ster.query_trace.agent
    viz: VizRegistry | None  # the enabled viz tools: the answer then carries their links


def sparql_payload(
    taxonomy: Taxonomy,
    query: str,
    base: str | None = None,
    **options: Unpack[PayloadOptions],
) -> dict[str, Any]:
    """Run a read-only SPARQL query and shape the answer for the wire.

    The single implementation behind both transports: ``POST /api/sparql_query`` and
    the MCP ``run_sparql`` tool call this, so a protocol is a way in and not a
    place where behaviour lives. Anything that should hold for one — the
    read-only guard, and whatever access control is layered on later — holds for
    the other by construction rather than by being remembered twice.

    *limit* caps the rows returned, not the rows computed: ``row_count`` stays
    the full count (when the source knows it). *offset* skips rows, to read the next
    page. Neither given (the REST endpoint, whose own page shows the table) returns
    every row.

    *timeout* (seconds) runs the query where it can be stopped; past it the
    answer is a ``timeout`` error. ``None`` runs it in-process, without a deadline.
    The answer carries the ``links`` of the enabled viz tools (*viz*), when there are any.
    """
    payload, result = run_query(taxonomy, query, options)
    if result is None:
        return payload
    return add_links(payload, result, query, base, options)


def add_links(
    payload: dict[str, Any], result: Any, query: str, base: str | None, options: PayloadOptions
) -> dict[str, Any]:
    """*payload* with the ``links`` of the viz tools that can draw *result*; unchanged when none can."""
    registry = options.get("viz")
    if registry is not None and (links := links_for(registry, result, query, base)):
        return {**payload, "links": links}
    return payload


def run_query(
    taxonomy: Taxonomy, query: str, options: PayloadOptions
) -> tuple[dict[str, Any], Any]:
    """The answer to *query*, with no view in it, and the result it was made from.

    The result is ``None`` when the run failed: the payload is then the failure the agent sees.
    Nothing here knows what a view is, so the data a query returns and the links offered to see
    it are two steps that can be taken apart.
    """
    run = SparqlRun.begin(query, options)
    if not is_read_only_sparql(query):
        return run.fail(Failure("read_only", "This server accepts SELECT/ASK queries only.")), None
    run.executing()
    answer = _execute(source_of(taxonomy), query, _window_of(options), options.get("timeout"))
    if isinstance(answer, Failure):
        return run.fail(answer), None
    result = answer.result
    trace = run.completed(result, _trace_bindings(taxonomy, result), options.get("token_usage"))
    return _answer_of(answer, trace), result


def _window_of(options: PayloadOptions) -> Window | None:
    """The rows asked for, or None when the caller wants them all."""
    limit, offset = options.get("limit"), options.get("offset")
    if limit is None and not offset:
        return None
    return Window.of(
        SPARQL_ROW_LIMIT if limit is None else limit, offset or 0, SPARQL_ROW_LIMIT_MAX
    )


def _execute(
    source: GraphSource, query: str, window: Window | None, timeout: float | None
) -> Answer | Failure:
    """The source's answer, or the :class:`Failure` that ended the run.

    A fault in running the query is the run's outcome, not an exception for the caller to meet: it is recorded
    with what failed and where, and handed back as the answer the agent sees.
    """
    try:
        answer = source.run(query, window, timeout)
    except Exception as exc:  # noqa: BLE001
        return Failure(
            "query_failed", f"{type(exc).__name__}: {exc}", exception_details(exc), timed=True
        )
    result = answer.result
    if result.error:
        return Failure(_failure_code(result), result.error, timed=not result.overloaded)
    return answer


def _failure_code(result: Any) -> str:
    """What an agent can branch on when a query ended in an error: refused, out of time, or simply wrong."""
    if result.overloaded:
        return "endpoint_overloaded"
    return "timeout" if result.timed_out else "query_error"


def _answer_of(answer: Answer, trace: dict[str, Any]) -> dict[str, Any]:
    """The wire answer: the columns, the page's rows and what says how to ask for the rest, and the trace."""
    base = {
        "columns": answer.result.columns,
        "query_type": answer.result.query_type,
        "trace": trace,
    }
    return paged(base, answer.page)


def _trace_bindings(taxonomy: Taxonomy, result: Any) -> list[dict[str, Any]]:
    """Describe URI-valued result cells without coupling the trace core to Taxonomy."""
    bindings: list[dict[str, Any]] = []
    for row in result.rows:
        for column, value in zip(result.columns, row, strict=False):
            if not _is_uri(value):
                continue
            kind = kind_of(taxonomy, value)
            item: dict[str, Any] = {
                "variable": column,
                "value": value,
                "term_type": "uri",
                "label": label_of(taxonomy, value),
            }
            if kind is not None:
                item["kind"] = kind
                item["rdf_types"] = list(getattr(_obj(taxonomy, value, kind), "types", []))
            bindings.append(item)
    return bindings


def _is_uri(value: str) -> bool:
    return value.startswith(("http://", "https://", "urn:"))


def query_trace(run_id: str, export: bool = False) -> dict[str, Any]:
    """Inspect or export a trace from the active JSONL recorder."""
    from .query_trace import get_recorder
    from .query_trace.answers import answer_for_run
    from .query_trace.jsonl import read_events
    from .query_trace.materialize import materialize_events
    from .query_trace.validation import validate_events

    recorder = get_recorder()
    path_for = getattr(recorder, "path_for", None)
    if path_for is None:
        return {"error": "trace_unavailable", "message": "Query tracing is not enabled."}
    try:
        path = path_for(run_id)
        events = list(read_events(path))
    except (FileNotFoundError, ValueError) as exc:
        return {"error": "trace_not_found", "message": str(exc)}
    errors = validate_events(events)
    if errors:
        return {"error": "invalid_trace", "errors": errors}
    first, last = events[0], events[-1]
    result: dict[str, Any] = {
        "run_id": run_id,
        "trace_id": first.trace_id,
        "question": first.payload.get("question", ""),
        "agent_question": first.payload.get("agent_question"),
        "agent_session_question": first.payload.get("agent_session_question"),
        "status": last.payload.get("status", "failed"),
        "event_count": len(events),
        "steps": sorted({event.step_id for event in events if event.step_id}),
    }
    if export:
        result["format"] = "trig"
        answer = answer_for_run(trace_root(path), run_id)
        result["trig"] = materialize_events(events, answer).serialize(format="trig")
    return result


class SparqlOptions(PayloadOptions, total=False):
    """Everything about a run_sparql call but the taxonomy and the query."""

    base: str | None


def run_sparql(taxonomy: Taxonomy, query: str, **options: Unpack[SparqlOptions]) -> dict[str, Any]:
    """MCP's name for :func:`sparql_payload` — kept so the tool schema is stable.

    *limit* defaults to SPARQL_ROW_LIMIT: an agent always gets a bounded answer,
    with ``truncated`` and the full ``row_count`` telling it when there is more.
    *timeout* defaults to SPARQL_TIMEOUT_S, for the same reason: an agent's query
    must not be able to hold the server.
    """
    defaults = SparqlOptions(limit=SPARQL_ROW_LIMIT, timeout=SPARQL_TIMEOUT_S)
    with_default: SparqlOptions = {**defaults, **options}
    return sparql_payload(taxonomy, query, **with_default)


_TIMELINE_ITEM_LIMIT = 200
_LIT_COUNT: Final = "count"


def _timeline_url(focus: str = "") -> str:
    """The running server's timeline page, or an empty string when unavailable."""
    from urllib.parse import quote  # noqa: PLC0415

    try:
        from .api_server import load_server_config  # noqa: PLC0415

        url, port = load_server_config()
    except Exception:  # noqa: BLE001 - a missing server must not fail the answer
        return ""
    page = f"{url}:{port}/timeline"
    return f"{page}?focus={quote(focus)}" if focus else page


def timeline(
    taxonomy: Taxonomy,
    uri: str = "",
    limit: int = _TIMELINE_ITEM_LIMIT,
    after: str | None = None,
    before: str | None = None,
) -> dict[str, Any]:
    """Moments in the file, or those the optional URI stands over.

    *after*/*before* bound which **moments** come back, not which entities are
    considered — the same rule :func:`sparql_payload` follows, for the same
    reason: an entity dated twice can be in range on one date and not the other.
    """
    import rdflib  # noqa: PLC0415

    from .store import full_graph_rdflib  # noqa: PLC0415
    from .time_shapes import (  # noqa: PLC0415
        anything_dated,
        dated_from,
        is_dated,
        span_of,
        timeline_items,
    )

    graph = full_graph_rdflib(taxonomy)
    if not anything_dated(graph):
        return {
            "items": [],
            _LIT_COUNT: 0,
            "span": None,
            "url": "",
            "note": "no dates in this file",
        }
    uris = (
        dated_from(graph, rdflib.URIRef(uri))
        if uri
        else sorted(
            {
                str(subject)
                for subject in graph.subjects()
                if isinstance(subject, rdflib.URIRef) and is_dated(graph, subject)
            }
        )
    )
    items = timeline_items(graph, uris, after, before)
    return {
        "items": items[: max(1, limit)],
        _LIT_COUNT: len(items),
        "truncated": len(items) > limit,
        "span": span_of(items),
        "url": _timeline_url(uri),
    }
