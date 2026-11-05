"""Which source a session's queries run on: the live endpoint when it has one, else the graph in memory."""

from __future__ import annotations

from ster.graph_source import LIVE_ENDPOINT_ATTRIBUTE, LocalSource
from ster.live_source import LiveSource
from ster.model import Taxonomy
from ster.sources import source_of


def test_a_session_without_an_endpoint_runs_on_the_graph_in_memory() -> None:
    assert isinstance(source_of(Taxonomy()), LocalSource)


def test_a_live_session_runs_on_its_endpoint() -> None:
    taxonomy = Taxonomy()
    setattr(taxonomy, LIVE_ENDPOINT_ATTRIBUTE, object())

    source = source_of(taxonomy)

    assert isinstance(source, LiveSource)
    assert source.live is True
