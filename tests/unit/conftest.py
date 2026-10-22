"""Fixtures shared by the unit tests of a live session, so each module states only what is its own."""

from __future__ import annotations

import pytest

from ster import knowledge, live_vocabulary
from ster.live_source import attach_live_endpoint
from ster.model import Taxonomy
from ster.sparql_endpoint import EndpointSource
from tests._fake_endpoint import FakeEndpoint


@pytest.fixture
def live_endpoint():
    """Starts an endpoint answering *reply* and a session live on it: ``start(reply) -> (server, taxonomy)``.

    What was read from an endpoint is forgotten before and after, and every server is closed.
    """
    servers: list[FakeEndpoint] = []
    live_vocabulary.forget_all()

    def start(reply):
        servers.append(FakeEndpoint(reply, threaded=True))
        taxonomy = Taxonomy()
        attach_live_endpoint(taxonomy, EndpointSource(servers[-1].url))
        return servers[-1], taxonomy

    yield start
    live_vocabulary.forget_all()
    for server in servers:
        server.close()


@pytest.fixture
def live_knowledge(live_endpoint):
    """``start(reply) -> (server, knowledge)``: the same, asked through the knowledge interface."""

    def start(reply):
        server, taxonomy = live_endpoint(reply)
        return server, knowledge.knowledge_of(taxonomy)

    return start
