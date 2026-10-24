"""The saved copy of a loaded endpoint: its key, its files, and the words that compare it with the endpoint now."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest

from ster import endpoint_cache as cache
from ster import sparql_endpoint as ep
from tests.support.fake_endpoint import DEAD_ENDPOINT, TTL, FakeEndpoint

CONSTRUCT_S_P_O_WHERE_S_P_O = "CONSTRUCT {?s ?p ?o} WHERE {?s ?p ?o}"

URL = "https://a.example/sparql"
GRAPH = "https://example.org/graphs/arch"
NOW = datetime(2026, 10, 13, 12, 0, tzinfo=UTC)
DATA = b"data"
TRIPLES = 4
LIMIT = 1000


@pytest.fixture(autouse=True)  # noqa: V103
def _cache_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path / "endpoints")
    monkeypatch.setattr(ep, "_CONFIG_FILE", tmp_path / "endpoint.json")


def _store(url=URL, **changes):
    """Save a copy; *changes* override graph, query, when, truncated or limit."""
    values = {"graph": None, "query": None, "when": NOW, "truncated": False, "limit": LIMIT}
    values.update(changes)
    cache.store(
        cache.Fetched(
            url,
            values["graph"],
            values["query"],
            TRIPLES,
            values["truncated"],
            values["limit"],
            values["when"],
        ),
        DATA,
    )


# ── the key ───────────────────────────────────────────────────────────────────


def test_the_key_is_stable():
    assert cache.key_for(URL, None, None) == cache.key_for(URL, None, None)


@pytest.mark.parametrize(
    "other",
    [
        (URL, GRAPH, None),
        (URL, None, CONSTRUCT_S_P_O_WHERE_S_P_O),
        ("https://b.example/x", None, None),
    ],
)
def test_the_key_differs_by_endpoint_graph_and_query(other):
    assert cache.key_for(*other) != cache.key_for(URL, None, None)


# ── the files ─────────────────────────────────────────────────────────────────


def test_a_stored_copy_is_found_again():
    _store()

    copy = cache.lookup(URL, None, None)

    assert copy is not None
    assert (copy.endpoint, copy.triples, copy.fetched_at, copy.truncated, copy.limit) == (
        URL,
        TRIPLES,
        NOW,
        False,
        LIMIT,
    )
    assert cache.read(copy) == DATA


def test_nothing_stored_is_no_copy():
    assert cache.lookup(URL, None, None) is None


def test_a_copy_of_another_graph_is_not_this_graph():
    _store(graph=GRAPH)

    assert cache.lookup(URL, None, None) is None and cache.lookup(URL, GRAPH, None) is not None


@pytest.mark.parametrize(
    "meta", ["not json", "[]", '{"triples": 1}', '{"fetched_at": "x", "triples": 1}']
)
def test_a_damaged_meta_is_no_copy(meta):
    _store()
    (cache.CACHE_DIR / cache.key_for(URL, None, None) / "meta.json").write_text(meta)

    assert cache.lookup(URL, None, None) is None


def test_a_missing_snapshot_is_no_copy():
    _store()
    (cache.CACHE_DIR / cache.key_for(URL, None, None) / "snapshot.ttl").unlink()

    assert cache.lookup(URL, None, None) is None


def test_the_meta_keeps_no_credentials_or_token():
    _store(url="https://user:secret@a.example/sparql?token=abc")

    text = (cache.CACHE_DIR / cache.key_for(URL, None, None) / "meta.json").read_text()

    assert "secret" not in text and "abc" not in text and json.loads(text)["endpoint"] == URL


def test_storing_in_an_unwritable_place_is_silent(tmp_path, monkeypatch):
    blocker = tmp_path / "file"
    blocker.write_text("")
    monkeypatch.setattr(cache, "CACHE_DIR", blocker / "endpoints")

    _store()  # must not raise


def test_storing_again_replaces_the_copy():
    _store(when=NOW - timedelta(days=2))
    _store(when=NOW)

    copy = cache.lookup(URL, None, None)
    assert copy is not None and copy.fetched_at == NOW


def test_only_the_latest_copies_are_kept():
    for n in range(cache.MAX_COPIES + 1):
        _store(url=f"https://e{n}.example/sparql", when=NOW + timedelta(minutes=n))

    assert cache.lookup("https://e0.example/sparql", None, None) is None
    assert cache.lookup(f"https://e{cache.MAX_COPIES}.example/sparql", None, None) is not None
    assert len(list(cache.CACHE_DIR.iterdir())) == cache.MAX_COPIES


# ── can the copy stand in for a read ──────────────────────────────────────────


def test_a_complete_copy_serves_any_limit():
    _store(truncated=False)
    copy = cache.lookup(URL, None, None)

    assert cache.usable(copy, LIMIT) and cache.usable(copy, 5)


def test_a_cut_short_copy_serves_only_the_same_limit():
    _store(truncated=True)
    copy = cache.lookup(URL, None, None)

    assert cache.usable(copy, LIMIT) and not cache.usable(copy, LIMIT * 2)


def test_a_copy_of_a_custom_query_has_no_limit_to_match():
    _store(query=CONSTRUCT_S_P_O_WHERE_S_P_O, truncated=False, limit=None)
    copy = cache.lookup(URL, None, CONSTRUCT_S_P_O_WHERE_S_P_O)

    assert cache.usable(copy, None)


# ── the words ─────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("ago", "text"),
    [
        (timedelta(seconds=20), "less than a minute"),
        (timedelta(minutes=5), "5 min"),
        (timedelta(hours=5, minutes=10), "5 h 10 min"),
        (timedelta(days=2, hours=3, minutes=40), "2 days 3 h"),
        (timedelta(days=1), "1 day 0 h"),
    ],
)
def test_age_in_days_and_hours(ago, text):
    assert cache.age_text(NOW - ago, NOW) == text


def test_an_age_in_the_future_reads_as_just_now():
    assert cache.age_text(NOW + timedelta(hours=1), NOW) == "less than a minute"


@pytest.mark.parametrize(
    ("now_size", "text"),
    [
        (5240, "+1,240 triples"),
        (3965, "-35 triples"),
        (4000, "no change in size"),
        (None, "size is unknown"),
    ],
)
def test_the_size_change(now_size, text):
    assert text in cache.delta_text(now_size, 4000)


# ── a load saves the copy ─────────────────────────────────────────────────────


@pytest.fixture
def serve():
    servers: list[FakeEndpoint] = []

    def start(reply=None):
        server = FakeEndpoint(reply) if reply else FakeEndpoint()
        servers.append(server)
        return server

    yield start
    for server in servers:
        server.close()


def test_a_properly_loaded_endpoint_is_saved(serve):
    server = serve()

    snapshot = ep.load(ep.EndpointSource(server.url))

    copy = cache.lookup(server.url, None, None)
    assert copy is not None and copy.triples == snapshot.triples and cache.read(copy) == TTL


def test_a_failed_load_saves_nothing():
    with pytest.raises(ep.EndpointError):
        ep.load(ep.EndpointSource(DEAD_ENDPOINT))

    assert cache.lookup(DEAD_ENDPOINT, None, None) is None


def test_an_empty_answer_saves_nothing(serve):
    server = serve((200, "text/turtle", b"@prefix ex: <https://example.org/e#> .\n"))

    ep.load(ep.EndpointSource(server.url))

    assert cache.lookup(server.url, None, None) is None


# ── loading from the saved copy ───────────────────────────────────────────────


def test_the_saved_copy_loads_without_the_network(serve):
    server = serve()
    ep.load(ep.EndpointSource(server.url))
    asked = len(server.requests)
    source = ep.EndpointSource(server.url)

    snapshot = ep.load(ep.EndpointSource(server.url, saved=ep.saved_copy(source)))

    assert len(server.requests) == asked and snapshot.triples > 0


def test_saved_copy_is_none_when_it_cannot_stand_in(serve):
    server = serve()
    ep.load(ep.EndpointSource(server.url, limit=2))  # cut short at 2 triples

    assert ep.saved_copy(ep.EndpointSource(server.url, limit=2)) is not None
    assert ep.saved_copy(ep.EndpointSource(server.url, limit=50_000)) is None


def test_the_tui_loader_uses_the_saved_copy_once_then_fetches(serve):
    server = serve()
    ep.load(ep.EndpointSource(server.url))
    source = ep.EndpointSource(server.url)
    load = ep.loader_for(ep.EndpointSource(server.url, saved=ep.saved_copy(source)))
    before = len(server.requests)

    _tax, notice = load(None)
    assert len(server.requests) == before and "saved copy" in (notice or "")

    load(None)  # R: fetch again
    assert len(server.requests) > before
