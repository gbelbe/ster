"""Throwaway SPARQL endpoints and sessions live on them."""

from __future__ import annotations

import pytest

from ster import knowledge, live_vocabulary
from ster.live_source import attach_live_endpoint
from ster.model import Taxonomy
from ster.sparql_endpoint import EndpointSource
from tests.support.fake_endpoint import FakeEndpoint, paged_reply


@pytest.fixture
def live_endpoint():
    """Starts an endpoint answering *reply* and a session live on it: ``start(reply) -> (server, taxonomy)``.

    What was read from an endpoint is forgotten before and after, and every server is closed.
    """
    servers: list[FakeEndpoint] = []
    live_vocabulary.forget_all()

    def start(reply):
        servers.append(FakeEndpoint(reply, threaded=True))
        live = Taxonomy()
        attach_live_endpoint(live, EndpointSource(servers[-1].url))
        return servers[-1], live

    yield start
    live_vocabulary.forget_all()
    for server in servers:
        server.close()


@pytest.fixture
def servers():
    """Starts endpoints on free local ports: ``start(reply) -> FakeEndpoint``; every one is closed afterwards.

    The default reply is one row of a SELECT, so a test that only needs an endpoint that answers asks for none.
    """
    started: list[FakeEndpoint] = []

    def start(reply=paged_reply(["s"], [["https://example.org/zoo#A"]])) -> FakeEndpoint:
        started.append(FakeEndpoint(reply, threaded=True))
        return started[-1]

    yield start
    for server in started:
        server.close()


@pytest.fixture  # noqa: V103  # pytest finds it by name
def live_knowledge(live_endpoint):
    """``start(reply) -> (server, knowledge)``: the same, asked through the knowledge interface."""

    def start(reply):
        server, live = live_endpoint(reply)
        return server, knowledge.knowledge_of(live)

    return start
