"""A source says whether its graph stays at an endpoint, so no caller has to look for the endpoint."""

from ster import graph_source
from ster.model import Taxonomy


def test_a_graph_held_here_is_not_live():
    assert graph_source.source_of(Taxonomy()).live is False


def test_a_graph_at_an_endpoint_is_live(live_endpoint):
    _server, taxonomy = live_endpoint({})

    assert graph_source.source_of(taxonomy).live is True
