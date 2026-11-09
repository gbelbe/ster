"""The SPARQL-endpoint adapter, against a local fake that behaves like GraphDB.

The real endpoint is behind a corporate network, so these drive a stdlib HTTP
server that records the request it got and answers with canned Turtle.
"""

from __future__ import annotations

import json
import time

import pytest

from ster import sparql_endpoint as ep
from ster.sparql_endpoint import EndpointError, EndpointSource, NotRdfError
from tests.support.fake_endpoint import DEAD_ENDPOINT, TTL, MisbehavingEndpoint
from tests.support.fake_endpoint import FakeEndpoint as _Fake


@pytest.fixture
def fake():
    servers: list[_Fake] = []

    def make(reply=(200, "text/turtle", TTL)) -> _Fake:
        servers.append(_Fake(reply))
        return servers[-1]

    yield make
    for server in servers:
        server.close()


@pytest.fixture
def misbehaving():
    servers: list[MisbehavingEndpoint] = []

    def make(behave) -> MisbehavingEndpoint:
        servers.append(MisbehavingEndpoint(behave))
        return servers[-1]

    yield make
    for server in servers:
        server.close()


TRIPLES_IN_TTL = 5  # two concepts: a type each, two labels and one broader link
CONCEPTS_IN_TTL = 2
REMEMBERED_LIMIT = 1234

# ── the query that is sent ────────────────────────────────────────────────────


def test_default_graph_query_has_the_limit():
    query = ep.build_query(EndpointSource("https://x/sparql", limit=50))

    assert query == "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o } LIMIT 50"


def test_named_graph_query_wraps_the_graph_clause():
    query = ep.build_query(EndpointSource("https://x/sparql", graph="https://g/1", limit=7))

    assert "GRAPH <https://g/1> { ?s ?p ?o }" in query
    assert query.endswith("LIMIT 7")


def test_custom_query_is_sent_verbatim_without_a_limit():
    own = "PREFIX ex: <https://e#> CONSTRUCT { ?s a ex:C } WHERE { ?s a ex:C }"

    assert ep.build_query(EndpointSource("https://x/sparql", query=own, limit=5)) == own


@pytest.mark.parametrize(
    "query",
    [
        "SELECT * WHERE { ?s ?p ?o } LIMIT 10",
        "ASK { ?s ?p ?o }",
        "INSERT DATA { <a> <b> <c> }",
    ],
)
def test_rejects_a_non_construct_custom_query(query):
    with pytest.raises(EndpointError, match="CONSTRUCT"):
        EndpointSource("https://x/sparql", query=query)


@pytest.mark.parametrize(
    "query",
    [
        "construct { ?s ?p ?o } where { ?s ?p ?o }",
        "# comment\nPREFIX a: <https://a#>\nBASE <https://b/>\nCONSTRUCT { ?s ?p ?o } WHERE {}",
        "DESCRIBE <https://e#a>",
    ],
)
def test_accepts_construct_after_a_prologue_in_any_case(query):
    EndpointSource("https://x/sparql", query=query)


def test_a_hash_inside_an_iri_is_not_a_comment():
    EndpointSource(
        "https://x/sparql", query="PREFIX e: <https://e#> CONSTRUCT { ?s ?p ?o } WHERE {}"
    )


@pytest.mark.parametrize("query", ["", "   \n", "# only a comment", "PREFIX a: <https://a#>"])
def test_a_query_with_no_form_is_rejected(query):
    with pytest.raises(EndpointError, match="CONSTRUCT"):
        EndpointSource("https://x/sparql", query=query)


def test_graph_and_query_are_mutually_exclusive():
    with pytest.raises(EndpointError, match="not both"):
        EndpointSource("https://x/sparql", graph="https://g", query="CONSTRUCT {} WHERE {}")


@pytest.mark.parametrize("url", ["ftp://x/sparql", "file:///etc/passwd", "not a url"])
def test_only_http_urls_are_endpoints(url):
    with pytest.raises(EndpointError, match="http"):
        EndpointSource(url)


def test_limit_must_be_positive():
    with pytest.raises(EndpointError, match="at least 1"):
        EndpointSource("https://x/sparql", limit=0)


# ── the request and the answer ────────────────────────────────────────────────


def test_request_is_a_form_post_accepting_turtle(fake):
    server = fake()

    ep.load(EndpointSource(server.url, limit=10))

    sent = server.requests[0]
    assert sent["headers"]["Accept"] == "text/turtle"
    assert sent["headers"]["Content-Type"] == "application/x-www-form-urlencoded"
    assert sent["query"].startswith("CONSTRUCT")


def test_load_builds_a_read_only_taxonomy_from_the_answer(fake):
    snapshot = ep.load(EndpointSource(fake().url))

    taxonomy = snapshot.taxonomy
    assert set(taxonomy.concepts) == {"https://example.org/e#Tent", "https://example.org/e#Dome"}
    assert taxonomy.file_path is None  # nothing to save to
    assert (
        snapshot.triples == TRIPLES_IN_TTL
    )  # the two concepts' triples, counted from the query store


def test_a_loaded_snapshot_answers_get_vocabulary_regression(fake):
    # Root cause: get_vocabulary read the files on disk, so on a snapshot (no file) the tool an agent
    # is told to call first answered "no_source_file", and the failure was remembered on the model.
    import json

    from ster import mcp_server

    taxonomy = ep.load(EndpointSource(fake().url)).taxonomy

    reply = mcp_server.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "get_vocabulary", "arguments": {}},
        },
        taxonomy,
    )
    out = json.loads(reply["result"]["content"][0]["text"])

    assert "error" not in out
    assert set(out["predicates"]) == {
        "skos:prefLabel",
        "skos:broader",
        "rdf:type",
    }
    assert out["shape"] == "skos"
    assert out["languages"] == ["en"]


def test_headers_are_sent(fake):
    server = fake()

    ep.load(EndpointSource(server.url, headers=(("Authorization", "Bearer s3cret"),)))

    assert server.requests[0]["headers"]["Authorization"] == "Bearer s3cret"


def test_a_header_value_never_appears_in_an_error(fake):
    server = fake((401, "text/plain", b"nope"))
    source = EndpointSource(server.url, headers=(("Authorization", "Bearer s3cret"),))

    with pytest.raises(EndpointError) as raised:
        ep.load(source)

    assert "s3cret" not in str(raised.value)
    assert "401" in str(raised.value)


def test_truncation_is_flagged_when_the_limit_is_hit(fake):
    snapshot = ep.load(EndpointSource(fake().url, limit=5))

    assert snapshot.truncated is True


def test_no_truncation_below_the_limit(fake):
    assert ep.load(EndpointSource(fake().url, limit=1000)).truncated is False


def test_a_custom_query_is_never_reported_truncated(fake):
    own = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }"

    assert ep.load(EndpointSource(fake().url, query=own, limit=1)).truncated is False


def test_http_error_names_the_status_and_url(fake):
    server = fake((500, "text/plain", b"boom"))

    with pytest.raises(EndpointError, match=r"answered 500"):
        ep.load(EndpointSource(server.url))


def test_unreachable_endpoint_is_a_clean_error():
    with pytest.raises(EndpointError, match="Could not reach"):
        ep.load(EndpointSource(DEAD_ENDPOINT))


def test_non_rdf_response_is_a_clean_error(fake):
    server = fake((200, "text/html", b"<html>login page</html>"))

    with pytest.raises(EndpointError, match="did not return RDF"):
        ep.load(EndpointSource(server.url))


def test_progress_reports_each_phase(fake):
    seen: list[tuple[int, str]] = []

    ep.load(EndpointSource(fake().url), progress=lambda pct, msg: seen.append((pct, msg)))

    assert [m for _p, m in seen] == [
        "Contacting the endpoint",
        "Receiving triples",
        "Building the model",
        "Preparing the query engine",
    ]
    assert [p for p, _m in seen] == sorted(p for p, _m in seen)


# ── the remembered limit ──────────────────────────────────────────────────────


def test_saved_limit_defaults_when_nothing_is_stored(tmp_path, monkeypatch):
    monkeypatch.setattr(ep, "_CONFIG_FILE", tmp_path / "endpoint.json")

    assert ep.saved_limit() == ep.DEFAULT_LIMIT


def test_saved_limit_round_trips(tmp_path, monkeypatch):
    monkeypatch.setattr(ep, "_CONFIG_FILE", tmp_path / "sub" / "endpoint.json")

    ep.save_limit(REMEMBERED_LIMIT)

    assert ep.saved_limit() == REMEMBERED_LIMIT


@pytest.mark.parametrize("stored", ["not json", '{"limit": 0}', '{"limit": "x"}', "[]"])
def test_a_bad_stored_limit_falls_back_to_the_default(tmp_path, monkeypatch, stored):
    config = tmp_path / "endpoint.json"
    config.write_text(stored)
    monkeypatch.setattr(ep, "_CONFIG_FILE", config)

    assert ep.saved_limit() == ep.DEFAULT_LIMIT


# ── the bytes loader and the native parse ─────────────────────────────────────


def test_native_index_from_bytes_matches_rdflib():
    import io

    import rdflib

    from ster import store
    from ster.store._graph_io import _native_index_from_stream

    native = _native_index_from_stream(io.BytesIO(TTL), "TURTLE")
    assert native is not None
    (index, by_type, _refs), _prefixes = native
    graph = rdflib.Graph()
    graph.parse(data=TTL, format="turtle")
    ref_index, ref_by_type, _ref_refs = store._graph_index(graph)

    assert set(index) == set(ref_index)
    assert {k: sorted(v) for k, v in by_type.items()} == {
        k: sorted(v) for k, v in ref_by_type.items()
    }


def test_endpoint_snapshot_skips_residue(monkeypatch):
    """A read-only snapshot is never saved, so the rdflib parse that records what
    the model dropped (for a later save) must not run."""
    from ster import store
    from ster.store import _snapshot

    monkeypatch.setattr(
        _snapshot, "graph_to_taxonomy", lambda *_a: pytest.fail("rdflib path must not run")
    )

    taxonomy = store.taxonomy_from_bytes(TTL)

    assert len(taxonomy.concepts) == CONCEPTS_IN_TTL


def test_query_store_is_loaded_from_the_raw_bytes():
    """A triple the model has no field for is still queryable from the snapshot."""
    from ster import store
    from ster.sparql_query import run_query_on_taxonomy

    data = TTL + b'@prefix ex: <https://example.org/e#> .\nex:Tent ex:colour "green" .\n'
    taxonomy = store.taxonomy_from_bytes(data)
    store.attach_query_store(taxonomy, data)

    result = run_query_on_taxonomy(
        taxonomy,
        "SELECT ?c WHERE { <https://example.org/e#Tent> <https://example.org/e#colour> ?c }",
    )

    assert result.error == ""
    assert result.rows == [["green"]] or result.rows == [['"green"']]


def test_falls_back_to_rdflib_without_pyoxigraph(monkeypatch):
    from ster import store
    from ster.store import _snapshot

    monkeypatch.setattr(_snapshot, "_native_index_from_stream", lambda *_a: None)

    taxonomy = store.taxonomy_from_bytes(TTL)

    assert set(taxonomy.concepts) == {"https://example.org/e#Tent", "https://example.org/e#Dome"}


# ── a URL or header that cannot be sent is refused before any request ─────────
SHORT_TIMEOUT = 0.5
ENDPOINT_DEADLINE_SLACK = 3.0  # seconds a giving-up read may overshoot its timeout


@pytest.mark.parametrize(
    "url",
    [
        "http://[::1",
        "http://127.0.0.1:99999/sparql",
        "http://",
        "http://host/a b",
        "http://host/a\nb",
        "http://exämple.com/sparql",
    ],
)
def test_a_url_no_client_could_send_is_a_clean_error(url):
    with pytest.raises(EndpointError):
        EndpointSource(url)


def test_credentials_in_the_url_are_refused_without_being_repeated():
    with pytest.raises(EndpointError, match="--header") as raised:
        EndpointSource("https://alice:s3cret@host/sparql")

    assert "s3cret" not in str(raised.value)
    assert "alice" not in str(raised.value)


@pytest.mark.parametrize(
    ("url", "shown"),
    [
        ("https://alice:s3cret@host:3030/ds/sparql?token=abc#frag", "https://host:3030/ds/sparql"),
        ("https://host/sparql", "https://host/sparql"),
        ("alice:s3cret@host/x?t=1", "host/x"),
        ("http://[::1", "<invalid URL>"),
    ],
)
def test_display_url_drops_credentials_query_and_fragment(url, shown):
    assert ep.display_url(url) == shown


def test_a_query_string_token_never_appears_in_an_error():
    source = EndpointSource(f"{DEAD_ENDPOINT}?token=abc123")

    with pytest.raises(EndpointError) as raised:
        ep.load(source)

    assert "abc123" not in str(raised.value)


@pytest.mark.parametrize(
    ("name", "value"),
    [("bad name", "x"), ("X-A", "line\nbreak"), ("X-A", "caf\u20ac"), ("", "x")],
)
def test_a_header_that_would_break_the_request_is_refused(name, value):
    with pytest.raises(EndpointError, match="header"):
        EndpointSource("https://x/sparql", headers=((name, value),))


def test_the_timeout_must_be_positive():
    with pytest.raises(EndpointError, match="timeout"):
        EndpointSource("https://x/sparql", timeout=0)


# ── a server that goes wrong ──────────────────────────────────────────────────


def test_a_silent_server_times_out_with_a_clear_message(misbehaving):
    server = misbehaving(lambda handler: time.sleep(1.5))

    with pytest.raises(EndpointError, match=r"did not answer within 0\.5 s"):
        ep.fetch(EndpointSource(server.url, timeout=SHORT_TIMEOUT))


def test_a_server_trickling_bytes_cannot_outlast_the_timeout(misbehaving):
    def trickle(handler):
        handler.send_response(200)
        handler.send_header("Content-Length", "100000")
        handler.end_headers()
        for _ in range(100):
            handler.wfile.write(b"#")
            handler.wfile.flush()
            time.sleep(0.1)

    server = misbehaving(trickle)
    started = time.monotonic()

    with pytest.raises(EndpointError, match="still sending"):
        ep.fetch(EndpointSource(server.url, timeout=1.0))

    assert time.monotonic() - started < ENDPOINT_DEADLINE_SLACK


def test_a_connection_dropped_mid_answer_is_a_clean_error_not_a_short_graph(misbehaving):
    def hang_up(handler):
        handler.send_response(200)
        handler.send_header("Content-Length", "5000")
        handler.end_headers()
        handler.wfile.write(b"@prefix ex: <https://e#> . ex:a a ex:C .")
        handler.wfile.flush()
        handler.connection.close()

    server = misbehaving(hang_up)

    with pytest.raises(EndpointError, match="closed the connection before the answer"):
        ep.load(EndpointSource(server.url))


def test_an_answer_over_the_size_cap_is_refused(fake, monkeypatch):
    monkeypatch.setattr(ep, "_MAX_ANSWER_BYTES", 50)

    with pytest.raises(EndpointError, match="ask for less"):
        ep.fetch(EndpointSource(fake().url))


@pytest.mark.parametrize("status", [301, 302, 307])
def test_a_redirect_is_reported_not_followed_and_sends_nothing_on(misbehaving, status):
    elsewhere = misbehaving(lambda handler: handler.send_response(200))

    def redirect(handler):
        handler.send_response(status)
        handler.send_header("Location", f"{elsewhere.url}?token=abc")
        handler.send_header("Content-Length", "0")
        handler.end_headers()

    server = misbehaving(redirect)
    source = EndpointSource(server.url, headers=(("Authorization", "Bearer s3cret"),))

    with pytest.raises(EndpointError, match="redirecting to") as raised:
        ep.fetch(source)

    assert elsewhere.url in str(raised.value)
    assert "abc" not in str(raised.value)
    assert elsewhere.requests == []  # the Authorization header went nowhere else


def test_the_servers_own_error_text_is_shown(fake):
    server = fake((400, "text/plain", b"Parse error: line 1, column 8\nmore detail"))

    with pytest.raises(EndpointError) as raised:
        ep.fetch(EndpointSource(server.url))

    assert "answered 400" in str(raised.value)
    assert "Parse error: line 1, column 8" in str(raised.value)
    assert "more detail" not in str(raised.value)


def test_a_refused_login_says_where_credentials_go(fake):
    with pytest.raises(EndpointError, match="--header 'Authorization"):
        ep.fetch(EndpointSource(fake((401, "text/plain", b"")).url))


def test_an_html_error_page_is_not_quoted(fake):
    server = fake((404, "text/html", b"<!DOCTYPE HTML PUBLIC><html>File not found</html>"))

    with pytest.raises(EndpointError) as raised:
        ep.fetch(EndpointSource(server.url))

    assert " answered 404 Not Found. Check the path" in str(raised.value)
    assert "DOCTYPE" not in str(raised.value)


def test_an_error_with_no_body_reads_cleanly(fake):
    with pytest.raises(EndpointError) as raised:
        ep.fetch(EndpointSource(fake((404, "text/plain", b"")).url))

    assert " answered 404 Not Found. Check the path" in str(raised.value)


def test_a_reply_that_is_not_rdf_is_distinguishable_from_one_that_did_not_arrive(fake):
    with pytest.raises(NotRdfError):
        ep.load(EndpointSource(fake((200, "text/html", b"<html>login</html>")).url))

    with pytest.raises(EndpointError) as unreachable:
        ep.load(EndpointSource(DEAD_ENDPOINT))
    assert not isinstance(unreachable.value, NotRdfError)


def test_an_empty_answer_is_flagged_and_the_viewer_is_told(fake):
    source = EndpointSource(fake((200, "text/turtle", b"")).url)

    assert ep.load(source).empty is True
    _taxonomy, notice = ep.loader_for(source)(None)
    assert notice == "The endpoint answered, but with no triples."


# ── certificates: the system's store, so a company's own authority is trusted ──


def test_the_endpoint_is_checked_against_the_system_certificates():
    import truststore

    assert isinstance(ep._ssl_context(), truststore.SSLContext)


def test_without_truststore_pythons_own_certificates_are_used(monkeypatch):
    import ssl

    from ster.dependencies import Dependency

    monkeypatch.setattr(
        ep, "_TRUSTSTORE", Dependency("no_such_module_for_ster_tests", "truststore>=0.9")
    )
    context = ep._ssl_context()
    assert isinstance(context, ssl.SSLContext)
    assert context.verify_mode == ssl.CERT_REQUIRED


def test_an_untrusted_certificate_says_what_to_do(monkeypatch):
    import ssl
    import urllib.error

    def refuse(*_args, **_kwargs):
        raise urllib.error.URLError(ssl.SSLCertVerificationError("self-signed certificate"))

    monkeypatch.setattr(ep._OPENER, "open", refuse)
    with pytest.raises(EndpointError) as caught:
        ep.fetch(EndpointSource(url="https://example.org/sparql"))
    assert "SSL_CERT_FILE" in str(caught.value)
    assert "self-signed certificate" in str(caught.value)


def test_an_untrusted_certificate_without_truststore_says_how_to_install_it(monkeypatch):
    import ssl
    import urllib.error

    from ster.dependencies import Dependency

    monkeypatch.setattr(
        ep, "_TRUSTSTORE", Dependency("no_such_module_for_ster_tests", "truststore>=0.9")
    )
    monkeypatch.setattr(
        ep._OPENER,
        "open",
        lambda *_a, **_k: (_ for _ in ()).throw(
            urllib.error.URLError(ssl.SSLCertVerificationError("self-signed certificate"))
        ),
    )
    with pytest.raises(EndpointError) as caught:
        ep.fetch(EndpointSource(url="https://example.org/sparql"))
    message = str(caught.value)
    assert "needs the truststore package, which is not installed" in message
    assert "Run: " in message
    assert "SSL_CERT_FILE" not in message


# ── query: any SELECT or ASK, with its columns in order ───────────────────────

RESULTS = "application/sparql-results+json"
QUERY_TIMEOUT = 5.0
SHORT_TIMEOUT_S = 0.3
SLOW_ANSWER_S = 1.5


def _results(variables: list[str], *rows: dict[str, str]) -> bytes:
    bindings = [
        {name: {"type": "literal", "value": value} for name, value in row.items()} for row in rows
    ]
    return json.dumps({"head": {"vars": variables}, "results": {"bindings": bindings}}).encode()


def _ask(answer: bool) -> bytes:
    return json.dumps({"head": {}, "boolean": answer}).encode()


def test_a_select_comes_back_with_its_columns_in_the_order_the_endpoint_names_them(fake):
    server = fake((200, RESULTS, _results(["b", "a"], {"a": "1", "b": "2"})))

    answer = ep.query(EndpointSource(server.url), "SELECT ?b ?a WHERE {}", QUERY_TIMEOUT)

    assert answer.columns == ["b", "a"]
    assert answer.rows == [["2", "1"]]
    assert answer.boolean is None


def test_a_variable_a_row_leaves_unbound_is_an_empty_cell(fake):
    server = fake((200, RESULTS, _results(["a", "b"], {"a": "1"}, {"b": "2"})))

    answer = ep.query(EndpointSource(server.url), "SELECT ?a ?b WHERE {}", QUERY_TIMEOUT)

    assert answer.rows == [["1", ""], ["", "2"]]


def test_an_ask_comes_back_as_its_boolean(fake):
    yes = fake((200, RESULTS, _ask(True)))
    no = fake((200, RESULTS, _ask(False)))

    assert ep.query(EndpointSource(yes.url), "ASK {}", QUERY_TIMEOUT).boolean is True
    assert ep.query(EndpointSource(no.url), "ASK {}", QUERY_TIMEOUT).boolean is False


def test_no_row_is_an_empty_list_with_the_columns_still_named(fake):
    server = fake((200, RESULTS, _results(["a"])))

    answer = ep.query(EndpointSource(server.url), "SELECT ?a WHERE {}", QUERY_TIMEOUT)

    assert (answer.columns, answer.rows) == (["a"], [])


def test_the_query_is_sent_as_the_endpoint_expects_it_with_the_login(fake):
    server = fake((200, RESULTS, _ask(True)))
    source = EndpointSource(server.url, login="alice", password="s3cret")

    ep.query(source, "ASK { ?s ?p ?o }", QUERY_TIMEOUT)

    [request] = server.requests
    assert request["query"] == "ASK { ?s ?p ?o }"
    assert request["headers"]["Accept"] == RESULTS
    assert request["headers"]["Authorization"].startswith("Basic ")


def test_an_answer_that_is_not_sparql_results_is_reported_as_such(fake):
    server = fake((200, "text/html", b"<html>log in</html>"))

    with pytest.raises(NotRdfError):
        ep.query(EndpointSource(server.url), "SELECT ?a WHERE {}", QUERY_TIMEOUT)


def test_an_error_status_is_an_endpoint_error_that_carries_the_complaint(fake):
    server = fake((400, "text/plain", b"Parse error at line 1"))

    with pytest.raises(EndpointError) as caught:
        ep.query(EndpointSource(server.url), "SELECT ?a WHERE {{{", QUERY_TIMEOUT)

    assert "Parse error at line 1" in str(caught.value)


def test_an_endpoint_that_does_not_answer_in_time_is_a_timeout(misbehaving):
    server = misbehaving(lambda handler: time.sleep(SLOW_ANSWER_S))

    with pytest.raises(ep.EndpointTimeout):
        ep.query(EndpointSource(server.url), "SELECT ?a WHERE {}", SHORT_TIMEOUT_S)


# ── who is asking: ster says so, as the endpoints' robot policies require ─────
#
# Regression: ster sent urllib's own "Python-urllib/3.x" and Wikidata answered 403 "Please set a user-agent and
# respect our robot policy", which ster then presented as a refusal of credentials. Any endpoint that applies the
# Wikimedia policy (or a firewall that drops unnamed clients) behaved the same.

JSON = "application/sparql-results+json"
ASK_TRUE = (200, JSON, b'{"head": {}, "boolean": true}')
ROWS = (200, JSON, b'{"head": {"vars": ["a"]}, "results": {"bindings": [{"a": {"value": "1"}}]}}')


def _agent_of(server) -> str:
    return server.requests[0]["headers"]["User-Agent"]


def _asked(reply, call):
    server = _Fake(reply)
    try:
        call(EndpointSource(server.url))
        return _agent_of(server)
    finally:
        server.close()


def test_a_fetch_names_ster_and_its_version_in_the_user_agent_regression():
    agent = _asked((200, "text/turtle", b"@prefix ex: <https://e/> . ex:a ex:p ex:b ."), ep.fetch)

    assert agent == ep.USER_AGENT
    assert agent.startswith("ster/")
    assert "Python-urllib" not in agent


def test_a_select_names_ster_in_the_user_agent_regression():
    assert _asked(ROWS, lambda s: ep.select(s, "SELECT ?a WHERE { ?s ?p ?a }", 5)) == ep.USER_AGENT


def test_a_query_names_ster_in_the_user_agent_regression():
    assert _asked(ASK_TRUE, lambda s: ep.query(s, "ASK { ?s ?p ?o }", 5)) == ep.USER_AGENT


def test_the_user_agent_says_where_to_reach_the_project():
    assert "https://github.com/gbelbe/ster" in ep.USER_AGENT


def test_the_user_agent_carries_only_the_name_and_the_version():
    from ster._version import __version__  # noqa: PLC0415

    assert ep.USER_AGENT.startswith(f"ster/{__version__} ")
    assert "@" not in ep.USER_AGENT


def test_a_user_agent_the_reader_gives_replaces_ours():
    server = _Fake(ASK_TRUE)
    try:
        source = EndpointSource(server.url, headers=(("User-Agent", "my-team-tool/2"),))
        ep.query(source, "ASK { ?s ?p ?o }", 5)
        sent = _agent_of(server)
    finally:
        server.close()

    assert sent == "my-team-tool/2"


def test_a_user_agent_given_in_lower_case_also_replaces_ours():
    server = _Fake(ASK_TRUE)
    try:
        source = EndpointSource(server.url, headers=(("user-agent", "my-team-tool/2"),))
        ep.fetch(source)
        sent = server.requests[0]["headers"]["User-Agent"]
    finally:
        server.close()

    assert sent == "my-team-tool/2"


SHORT_NAMESPACES_WAIT_S = 0.2  # what the reader is willing to wait for the prefixes in that test
SILENT_FOR_S = 1.0  # how long the endpoint says nothing
SLOW_NAMESPACES_PATIENCE_S = 0.9  # under SILENT_FOR_S: the reader gave up before the endpoint spoke


# ── the namespaces an endpoint keeps (the RDF4J protocol; a store without it is simply not asked twice) ──


def _namespaces_reply(rows: list[tuple[str, str]]) -> tuple[int, str, bytes]:
    body = {
        "head": {"vars": ["prefix", "namespace"]},
        "results": {
            "bindings": [
                {
                    "prefix": {"type": "literal", "value": p},
                    "namespace": {"type": "literal", "value": n},
                }
                for p, n in rows
            ]
        },
    }
    return 200, "application/sparql-results+json", json.dumps(body).encode()


def test_the_namespaces_an_endpoint_keeps_are_read_from_its_namespaces_resource():
    server = _Fake(ASK_TRUE)
    server.get_reply = _namespaces_reply(
        [("ao", "https://ontology.example/ao/"), ("zoo", "https://example.org/zoo#")]
    )
    try:
        found = ep.namespaces(EndpointSource(server.url))
        asked = server.gets[0]["path"]
    finally:
        server.close()

    assert found == {"ao": "https://ontology.example/ao/", "zoo": "https://example.org/zoo#"}
    assert asked.endswith("/namespaces")


def test_the_namespaces_are_asked_with_the_login_and_the_user_agent():
    server = _Fake(ASK_TRUE)
    server.get_reply = _namespaces_reply([])
    try:
        ep.namespaces(EndpointSource(server.url, login="registry", password="secret"))
        headers = server.gets[0]["headers"]
    finally:
        server.close()

    assert headers["Authorization"].startswith("Basic ")
    assert headers["User-Agent"] == ep.USER_AGENT


@pytest.mark.parametrize(
    "reply",
    [
        (404, "text/plain", b""),
        (500, "text/plain", b"boom"),
        (200, "text/html", b"<html>"),
        (200, "application/sparql-results+json", b"[1]"),
    ],
)
def test_an_endpoint_without_the_resource_or_with_a_wrong_answer_has_no_namespaces_and_no_error(
    reply,
):
    server = _Fake(ASK_TRUE)
    server.get_reply = reply
    try:
        found = ep.namespaces(EndpointSource(server.url))
    finally:
        server.close()

    assert found == {}


def test_an_unreachable_endpoint_has_no_namespaces_and_no_error():
    assert ep.namespaces(EndpointSource(DEAD_ENDPOINT)) == {}


def test_the_namespaces_of_a_slow_endpoint_are_not_waited_for(monkeypatch):
    monkeypatch.setattr(ep, "NAMESPACES_TIMEOUT_S", SHORT_NAMESPACES_WAIT_S)
    slow = MisbehavingEndpoint(lambda handler: time.sleep(SILENT_FOR_S))
    try:
        started = time.monotonic()
        found = ep.namespaces(EndpointSource(slow.url))
        took = time.monotonic() - started
    finally:
        slow.close()

    assert found == {}
    assert took < SLOW_NAMESPACES_PATIENCE_S
