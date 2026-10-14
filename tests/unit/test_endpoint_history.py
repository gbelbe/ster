"""The remembered SPARQL endpoints: the list rules, the file they live in, and when one is added."""

from __future__ import annotations

import json

import pytest

from ster import endpoint_history as hist
from ster import sparql_endpoint as ep
from tests._fake_endpoint import DEAD_ENDPOINT, FakeEndpoint

URL_A = "https://a.example/sparql"
URL_B = "https://b.example/sparql"
REMEMBERED_LIMIT = 4200
EMPTY_ANSWER = b"@prefix ex: <https://example.org/e#> .\n"


@pytest.fixture
def config(tmp_path, monkeypatch):
    path = tmp_path / "endpoint.json"
    monkeypatch.setattr(ep, "_CONFIG_FILE", path)
    return path


# ── the list rules ────────────────────────────────────────────────────────────


def test_bumped_puts_the_newest_first():
    assert hist.bumped([URL_A], URL_B) == [URL_B, URL_A]


def test_bumped_moves_a_known_url_to_the_top_without_duplicating_it():
    assert hist.bumped([URL_A, URL_B], URL_B) == [URL_B, URL_A]


def test_bumped_keeps_only_the_ten_latest():
    old = [f"https://e{i}.example/sparql" for i in range(hist.MAX_ENTRIES)]

    result = hist.bumped(old, URL_A)

    assert len(result) == hist.MAX_ENTRIES
    assert result[0] == URL_A and old[-1] not in result


def test_entries_ignores_what_is_not_a_url_string():
    assert hist.entries([URL_A, 3, None, "", "  ", URL_B]) == [URL_A, URL_B]


def test_entries_of_something_that_is_not_a_list_is_empty():
    assert hist.entries({"a": 1}) == [] and hist.entries(None) == []


# ── the file ──────────────────────────────────────────────────────────────────


def test_history_of_a_missing_file_is_empty(config):
    assert ep.endpoint_history() == []


@pytest.mark.parametrize("stored", ["not json", "[]", '{"history": "x"}', '{"history": [1, 2]}'])
def test_history_of_a_corrupt_file_is_empty(config, stored):
    config.write_text(stored)

    assert ep.endpoint_history() == []


def test_remember_endpoint_round_trips_newest_first(config):
    ep.remember_endpoint(URL_A)
    ep.remember_endpoint(URL_B)

    assert ep.endpoint_history() == [URL_B, URL_A]


def test_remember_endpoint_never_stores_credentials_or_a_token(config):
    ep.remember_endpoint("https://user:secret@a.example/sparql?token=abc#frag")

    assert ep.endpoint_history() == [URL_A]
    assert "secret" not in config.read_text() and "abc" not in config.read_text()


def test_remember_endpoint_in_an_unwritable_place_is_silent(tmp_path, monkeypatch):
    blocker = tmp_path / "file"
    blocker.write_text("")
    monkeypatch.setattr(ep, "_CONFIG_FILE", blocker / "endpoint.json")

    ep.remember_endpoint(URL_A)  # must not raise


def test_remember_endpoint_keeps_the_saved_limit(config):
    ep.save_limit(REMEMBERED_LIMIT)

    ep.remember_endpoint(URL_A)

    assert ep.saved_limit() == REMEMBERED_LIMIT


def test_save_limit_keeps_the_history_regression(config):
    # Root cause: save_limit rewrote the whole file as {"limit": n}, which would
    # silently drop the endpoint history stored beside it.
    ep.remember_endpoint(URL_A)

    ep.save_limit(REMEMBERED_LIMIT)

    assert ep.endpoint_history() == [URL_A]
    assert json.loads(config.read_text())["limit"] == REMEMBERED_LIMIT


# ── when an endpoint is remembered ────────────────────────────────────────────
@pytest.fixture
def serve():
    servers: list[FakeEndpoint] = []

    def start(reply=None) -> FakeEndpoint:
        server = FakeEndpoint(reply) if reply else FakeEndpoint()
        servers.append(server)
        return server

    yield start
    for server in servers:
        server.close()


def test_a_properly_loaded_endpoint_is_remembered(config, serve):
    server = serve()

    ep.load(ep.EndpointSource(server.url))

    assert ep.endpoint_history() == [server.url]


def test_an_unreachable_endpoint_is_not_remembered(config):
    with pytest.raises(ep.EndpointError):
        ep.load(ep.EndpointSource(DEAD_ENDPOINT))

    assert ep.endpoint_history() == []


def test_an_answer_that_is_not_rdf_is_not_remembered(config, serve):
    server = serve((200, "text/turtle", b"this is { not rdf"))

    with pytest.raises(ep.NotRdfError):
        ep.load(ep.EndpointSource(server.url))

    assert ep.endpoint_history() == []


def test_an_endpoint_with_no_triples_is_not_remembered(config, serve):
    server = serve((200, "text/turtle", EMPTY_ANSWER))

    ep.load(ep.EndpointSource(server.url))

    assert ep.endpoint_history() == []
