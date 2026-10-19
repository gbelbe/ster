"""Opening an endpoint live: the schema is read, the queries stay at the endpoint, no copy is kept."""

from __future__ import annotations

import pytest
from rdflib.namespace import OWL, RDFS, SKOS

from ster import endpoint_cache, graph_origin, live_schema
from ster import sparql_endpoint as ep
from ster.cli import _endpoint_plan as plan
from ster.endpoint_probe import EndpointInfo
from ster.graph_source import LocalSource, live_endpoint_of, source_of
from ster.live_source import LiveSource
from ster.query_shaping import Window
from ster.sparql_endpoint import EndpointError, EndpointSource
from tests._fake_endpoint import FakeEndpoint

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it

NS = "https://example.org/zoo#"
GB = 1024**3
SCHEMA_TTL = (
    f"@prefix owl: <{OWL}> .\n@prefix rdfs: <{RDFS}> .\n@prefix skos: <{SKOS}> .\n"
    "@prefix ex: <https://example.org/zoo#> .\n"
    'ex:Animal a owl:Class ; rdfs:label "Animal"@en .\n'
    'ex:Cat a owl:Class ; rdfs:subClassOf ex:Animal ; rdfs:label "Cat"@en .\n'
    'ex:eats a owl:ObjectProperty ; rdfs:domain ex:Animal ; rdfs:label "eats"@en .\n'
).encode()
SMALL_CAP = 3
CHOSEN_LIMIT = 123
SHORT_WAIT_S = 0.3
SLOW_S = 1.5
PAGE = 25
INDIVIDUALS = [[f"{NS}felix{i}"] for i in range(60)]


def _endpoint_answering(rows=INDIVIDUALS) -> FakeEndpoint:
    """Turtle for the schema CONSTRUCT, paged rows for everything else."""

    def reply(query: str):
        if query.lstrip().upper().startswith("CONSTRUCT"):
            return 200, "text/turtle", SCHEMA_TTL
        from tests._fake_endpoint import paged_reply  # noqa: PLC0415

        return paged_reply(["s"], rows)(query)

    return FakeEndpoint(reply)


@pytest.fixture
def server():
    servers: list[FakeEndpoint] = []

    def start() -> FakeEndpoint:
        servers.append(_endpoint_answering())
        return servers[-1]

    yield start
    for each in servers:
        each.close()


def _live(url: str, **options) -> EndpointSource:
    return EndpointSource(url, live=True, **options)


# ── what a live source may be ─────────────────────────────────────────────────


def test_a_live_source_reads_the_default_graph_only():
    with pytest.raises(EndpointError, match="default graph"):
        EndpointSource("https://example.org/sparql", live=True, graph=f"{NS}g")


def test_a_live_source_cannot_carry_a_query_of_its_own():
    with pytest.raises(EndpointError, match="default graph"):
        EndpointSource(
            "https://example.org/sparql",
            live=True,
            query="CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
        )


def test_a_source_is_not_live_unless_asked():
    assert EndpointSource("https://example.org/sparql").live is False


# ── what is asked of the endpoint ─────────────────────────────────────────────


def test_the_schema_query_is_a_capped_construct():
    query = live_schema.schema_query()

    assert query.startswith("CONSTRUCT")
    assert query.endswith(f"LIMIT {live_schema.SCHEMA_TRIPLES_CAP}")


@pytest.mark.parametrize(
    "term",
    [
        OWL.Class,
        RDFS.Class,
        OWL.ObjectProperty,
        OWL.DatatypeProperty,
        OWL.Ontology,
        SKOS.ConceptScheme,
    ],
)
def test_the_schema_query_asks_for_each_kind_of_schema_term(term):
    assert f"<{term}>" in live_schema.schema_query()


def test_the_schema_query_lists_its_kinds_as_one_values_block():
    kinds = " ".join(f"<{kind}>" for kind in live_schema.schema_kinds())

    assert f"VALUES ?kind {{ {kinds} }}" in live_schema.schema_query()


def test_the_schema_query_builds_the_triples_it_reads():
    assert live_schema.schema_query().startswith("CONSTRUCT { ?s ?p ?o } WHERE { ")


def test_the_schema_query_asks_for_top_concepts_both_ways():
    query = live_schema.schema_query()

    assert f"<{SKOS.topConceptOf}>" in query
    assert f"<{SKOS.hasTopConcept}>" in query


def test_a_live_source_sends_the_schema_query(server):
    endpoint = server()

    ep.load(_live(endpoint.url))

    assert endpoint.requests[0]["query"] == live_schema.schema_query()


def test_a_source_that_is_not_live_still_sends_its_ordinary_query(server):
    endpoint = server()

    ep.load(EndpointSource(endpoint.url, limit=10))

    assert endpoint.requests[0]["query"] == ep.build_query(EndpointSource(endpoint.url, limit=10))
    assert "VALUES ?kind" not in endpoint.requests[0]["query"]


# ── what the session holds ────────────────────────────────────────────────────


def test_the_session_holds_the_schema(server):
    snapshot = ep.load(_live(server().url))

    assert {f"{NS}Animal", f"{NS}Cat"} <= set(snapshot.taxonomy.owl_classes)
    assert f"{NS}eats" in snapshot.taxonomy.owl_properties
    assert snapshot.taxonomy.owl_individuals == {}


def test_the_session_is_marked_live_on_its_endpoint(server):
    source = _live(server().url)

    snapshot = ep.load(source)

    assert live_endpoint_of(snapshot.taxonomy) is source
    assert isinstance(source_of(snapshot.taxonomy), LiveSource)


def test_a_session_that_is_not_live_is_marked_by_nothing(server):
    snapshot = ep.load(EndpointSource(server().url, limit=100))

    assert live_endpoint_of(snapshot.taxonomy) is None
    assert isinstance(source_of(snapshot.taxonomy), LocalSource)


def test_no_query_store_is_built_for_a_live_session(server):
    from ster.store import query_store_of  # noqa: PLC0415

    snapshot = ep.load(_live(server().url))

    assert query_store_of(snapshot.taxonomy) is None


def test_nothing_is_saved_for_a_live_session(server):
    source = _live(server().url)

    ep.load(source)

    assert endpoint_cache.lookup(source.url, None, None) is None


def test_the_endpoint_is_still_remembered_for_the_menu(server, monkeypatch):
    remembered: list[str] = []
    monkeypatch.setattr(ep, "remember_endpoint", remembered.append)
    source = _live(server().url)

    ep.load(source)

    assert remembered == [source.url]


def test_a_schema_cut_by_the_cap_says_so(server, monkeypatch):
    monkeypatch.setattr(live_schema, "SCHEMA_TRIPLES_CAP", SMALL_CAP)
    snapshot = ep.load(_live(server().url))

    assert snapshot.truncated is True


def test_a_complete_schema_is_not_called_cut(server):
    assert ep.load(_live(server().url)).truncated is False


# ── what the reader is told ───────────────────────────────────────────────────


def test_the_loader_gives_the_notice_of_a_live_session(server):
    taxonomy, notice = ep.loader_for(_live(server().url))(None)

    assert live_endpoint_of(taxonomy) is not None
    assert notice is not None
    assert "live" in notice.lower()
    assert "schema" in notice.lower()


def test_the_origin_of_a_live_session_says_it_is_live(server):
    ep.loader_for(_live(server().url))(None)

    origin = graph_origin.current()
    assert origin is not None
    assert origin.loaded_from == "endpoint (live)"


def test_a_cut_schema_is_told_in_the_notice(server, monkeypatch):
    monkeypatch.setattr(live_schema, "SCHEMA_TRIPLES_CAP", SMALL_CAP)

    _taxonomy, notice = ep.loader_for(_live(server().url))(None)

    assert notice is not None
    assert "cut" in notice.lower()


# ── the menu ──────────────────────────────────────────────────────────────────


class _Answers:
    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.asked: list[dict] = []

    def __call__(self, prompt: str, **options) -> str:
        self.asked.append({"prompt": prompt, **options})
        return self.replies.pop(0)


BIG = EndpointInfo(triples=500_000_000)
SMALL = EndpointInfo(triples=50_000)


def test_live_is_the_default_when_everything_would_not_fit():
    ask = _Answers("live")

    plan.choose_live(BIG, 2 * GB, ask)

    assert ask.asked[0]["default"] == "live"


def test_a_copy_is_the_default_when_everything_fits():
    ask = _Answers("copy")

    plan.choose_live(SMALL, 8 * GB, ask)

    assert ask.asked[0]["default"] == "copy"


def test_live_is_the_default_when_the_size_is_unknown_and_no_preview_can_be_trusted():
    ask = _Answers("live")

    plan.choose_live(EndpointInfo(None), 2 * GB, ask)

    assert ask.asked[0]["default"] == "live"


@pytest.mark.parametrize(("reply", "expected"), [("live", True), ("copy", False)])
def test_the_answer_is_whether_to_stay_live(reply, expected):
    assert plan.choose_live(BIG, 2 * GB, _Answers(reply)) is expected


def test_both_ways_are_offered():
    ask = _Answers("copy")

    plan.choose_live(SMALL, 8 * GB, ask)

    assert ask.asked[0]["choices"] == ["live", "copy"]


def test_the_question_says_what_live_means():
    ask = _Answers("copy")

    plan.choose_live(SMALL, 8 * GB, ask)

    prompt = ask.asked[0]["prompt"].lower()
    assert "nothing is copied" in prompt


# ── the whole path, as an agent walks it ──────────────────────────────────────


def test_a_listing_goes_to_the_endpoint_page_by_page(server):
    endpoint = server()
    taxonomy = ep.load(_live(endpoint.url)).taxonomy

    answer = source_of(taxonomy).run(
        "SELECT ?s WHERE { ?s ?p ?o } ORDER BY ?s", Window(PAGE, 0), None
    )

    assert len(answer.page.rows) == PAGE
    assert answer.page.has_more is True
    assert endpoint.requests[-1]["query"].endswith(f"LIMIT {PAGE + 1}")


# ── the home-menu flow ────────────────────────────────────────────────────────


def _menu(monkeypatch, *, live: bool):
    from ster.cli import _endpoint  # noqa: PLC0415

    monkeypatch.setattr(_endpoint, "choose_live", lambda *_a: live)
    monkeypatch.setattr(_endpoint, "choose_limit", lambda *_a: CHOSEN_LIMIT)
    monkeypatch.setattr(_endpoint, "save_limit", lambda _limit: None)
    monkeypatch.setattr(_endpoint, "_with_saved_copy", lambda source, _scope: source)
    return _endpoint


def test_staying_live_sets_the_source_live_and_asks_no_limit(monkeypatch):
    menu = _menu(monkeypatch, live=True)
    monkeypatch.setattr(
        menu, "choose_limit", lambda *_a: pytest.fail("a live session has no limit")
    )

    opened = menu._opened_as(EndpointSource("https://example.org/sparql"), SMALL)

    assert opened.live is True


def test_loading_a_copy_asks_the_limit_and_stays_not_live(monkeypatch):
    menu = _menu(monkeypatch, live=False)

    opened = menu._opened_as(EndpointSource("https://example.org/sparql"), SMALL)

    assert opened.live is False
    assert opened.limit == CHOSEN_LIMIT


def test_a_named_graph_is_not_offered_live(monkeypatch):
    menu = _menu(monkeypatch, live=True)

    opened = menu._opened_as(EndpointSource("https://example.org/sparql", graph=f"{NS}g"), SMALL)

    assert opened.live is False


def test_a_query_of_the_readers_own_is_not_offered_live(monkeypatch):
    menu = _menu(monkeypatch, live=True)
    own = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"

    opened = menu._opened_as(EndpointSource("https://example.org/sparql", query=own), SMALL)

    assert opened.live is False


def test_a_live_session_is_not_refused_for_its_size(monkeypatch):
    monkeypatch.setattr(plan, "available_memory", lambda: 1)

    plan.ensure_fits(EndpointSource("https://example.org/sparql", live=True, limit=10**9))


# ── a schema that cannot be read ──────────────────────────────────────────────


def _construct_fails(status: int, message: bytes) -> FakeEndpoint:
    def reply(query: str):
        if query.lstrip().upper().startswith("CONSTRUCT"):
            return status, "text/plain", message
        from tests._fake_endpoint import paged_reply  # noqa: PLC0415

        return paged_reply(["s"], INDIVIDUALS)(query)

    return FakeEndpoint(reply)


def test_a_schema_the_endpoint_cannot_give_leaves_the_session_open_and_says_why():
    server = _construct_fails(500, b"cannot unfold")
    try:
        taxonomy, notice = ep.loader_for(_live(server.url))(None)
    finally:
        server.close()

    assert live_endpoint_of(taxonomy) is not None
    assert taxonomy.owl_classes == {}
    assert notice is not None
    assert "schema could not be read" in notice
    assert "cannot unfold" in notice


def test_a_schema_that_times_out_leaves_the_session_open(monkeypatch):
    import time  # noqa: PLC0415

    from ster import live_source  # noqa: PLC0415

    monkeypatch.setattr(live_source, "LIVE_TIMEOUT_S", SHORT_WAIT_S)
    server = FakeEndpoint(lambda _q: time.sleep(SLOW_S) or (200, "text/turtle", SCHEMA_TTL))
    try:
        taxonomy, notice = ep.loader_for(_live(server.url))(None)
    finally:
        server.close()

    assert live_endpoint_of(taxonomy) is not None
    assert notice is not None
    assert "did not answer within" in notice


@pytest.mark.parametrize("status", [401, 403])
def test_refused_credentials_still_stop_the_session(status):
    server = _construct_fails(status, b"no")
    try:
        with pytest.raises(ep.EndpointAuthError):
            ep.loader_for(_live(server.url))(None)
    finally:
        server.close()


def test_the_schema_read_never_waits_longer_than_a_live_query(monkeypatch):
    seen: list[float] = []
    real = ep.fetch

    def spy(source, progress=None):
        seen.append(source.timeout)
        return real(source, progress)

    monkeypatch.setattr(ep, "fetch", spy)
    server = _endpoint_answering()
    try:
        ep.load(EndpointSource(server.url, live=True, timeout=ep.DEFAULT_TIMEOUT))
    finally:
        server.close()

    assert seen == [live_source_timeout()]


def live_source_timeout() -> float:
    from ster import live_source  # noqa: PLC0415

    return live_source.LIVE_TIMEOUT_S


def test_a_live_endpoint_is_remembered_even_when_its_schema_was_empty(monkeypatch):
    remembered: list[str] = []
    monkeypatch.setattr(ep, "remember_endpoint", remembered.append)
    server = _construct_fails(500, b"cannot unfold")
    try:
        ep.load(_live(server.url))
    finally:
        server.close()

    assert remembered == [server.url]
