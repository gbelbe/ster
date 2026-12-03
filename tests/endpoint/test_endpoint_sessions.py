"""The endpoint client as the TUI's port: what is recent, what is refused before any request, and the session built."""

from __future__ import annotations

import pytest

from ster import endpoint_sessions as sessions
from ster import sparql_endpoint as ep
from ster.core.ports import EndpointChoice, EndpointRefused
from ster.endpoint_sessions import SparqlEndpointSessions

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests

URL = "https://a.example/sparql"
GRAPH = "https://a.example/g1"
LIMIT = 1234


@pytest.fixture
def config(tmp_path, monkeypatch):
    monkeypatch.setattr(ep, "_CONFIG_FILE", tmp_path / "endpoint.json")
    return tmp_path / "endpoint.json"


@pytest.fixture
def built(monkeypatch):
    """The sources the adapter built, with no loader that could reach the network."""
    sources: list[ep.EndpointSource] = []

    def loader_for(source):  # type: ignore[no-untyped-def]
        sources.append(source)
        return lambda progress: (None, None)

    monkeypatch.setattr(sessions, "loader_for", loader_for)
    return sources


# ── what is recent ───────────────────────────────────────────────────────────


def test_the_recent_endpoints_are_the_ones_that_loaded_properly_newest_first(config) -> None:
    ep.remember_endpoint("https://old.example/sparql")
    ep.remember_endpoint(URL)
    assert SparqlEndpointSessions().recent() == [URL, "https://old.example/sparql"]


def test_nothing_is_recent_before_anything_loaded(config) -> None:
    assert SparqlEndpointSessions().recent() == []


# ── what is refused before any request ───────────────────────────────────────


@pytest.mark.parametrize(
    ("choice", "why"),
    [
        (EndpointChoice(""), "Type the address of an endpoint."),
        (EndpointChoice("   "), "Type the address of an endpoint."),
        (
            EndpointChoice("not an address"),
            "'not an address' is not an http(s) SPARQL endpoint URL.",
        ),
        (
            EndpointChoice("ftp://a.example/x"),
            "'ftp://a.example/x' is not an http(s) SPARQL endpoint URL.",
        ),
        (EndpointChoice(URL, header="oops"), "A header must look like 'Name: value', not 'oops'."),
        (EndpointChoice(URL, header=": v"), "A header must look like 'Name: value', not ': v'."),
    ],
)
def test_a_choice_that_cannot_be_opened_is_refused_in_words_for_the_form(
    choice, why, config
) -> None:
    assert SparqlEndpointSessions().refusal(choice) == why


@pytest.mark.parametrize(
    "choice",
    [
        EndpointChoice(URL),
        EndpointChoice(URL, GRAPH),
        EndpointChoice(URL, header="Authorization: Bearer x"),
        EndpointChoice(f"  {URL}  "),
    ],
)
def test_a_choice_that_can_be_opened_is_not_refused(choice, config) -> None:
    assert SparqlEndpointSessions().refusal(choice) is None


# ── the session ──────────────────────────────────────────────────────────────


def test_the_session_reads_the_address_the_named_graph_and_the_header_with_the_saved_row_limit(
    config, built
) -> None:
    ep.save_limit(LIMIT)
    loader, shown = SparqlEndpointSessions().session(
        EndpointChoice(f" {URL} ", f" {GRAPH} ", "Authorization: Bearer x")
    )
    [source] = built
    assert callable(loader)
    assert shown == URL
    assert (source.url, source.graph, source.limit) == (URL, GRAPH, LIMIT)
    assert source.headers == (("Authorization", "Bearer x"),)
    assert (source.live, source.query, source.login) == (False, None, None)


def test_without_a_graph_or_a_header_the_default_graph_is_read(config, built) -> None:
    SparqlEndpointSessions().session(EndpointChoice(URL))
    [source] = built
    assert (source.graph, source.headers) == (None, ())


def test_the_name_shown_never_carries_a_query_string(config, built) -> None:
    _, shown = SparqlEndpointSessions().session(EndpointChoice(f"{URL}?token=secret"))
    assert shown == URL


def test_a_choice_that_cannot_be_opened_raises_the_refusal_and_builds_nothing(
    config, built
) -> None:
    with pytest.raises(EndpointRefused, match="Type the address of an endpoint."):
        SparqlEndpointSessions().session(EndpointChoice(""))
    with pytest.raises(EndpointRefused, match="A header must look like"):
        SparqlEndpointSessions().session(EndpointChoice(URL, header="oops"))
    assert built == []
