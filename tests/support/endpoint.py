"""A throwaway SPARQL endpoint as a fixture, for the conftests that need one."""

from __future__ import annotations

import pytest

from tests.support.fake_endpoint import FakeEndpoint


@pytest.fixture
def serve():
    """A throwaway SPARQL endpoint per call, closed at the end of the test: ``serve(reply=None)``."""
    servers: list[FakeEndpoint] = []

    def start(reply=None) -> FakeEndpoint:
        server = FakeEndpoint(reply) if reply else FakeEndpoint()
        servers.append(server)
        return server

    yield start
    for server in servers:
        server.close()
