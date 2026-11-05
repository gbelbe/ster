"""Which source a session's queries run on: the choice between the adapters of the :class:`~ster.graph_source.GraphSource` port.

The port module names no adapter; this one picks among them, so the live adapter is imported only for a session that
is live.
"""

from __future__ import annotations

from .graph_source import GraphSource, LocalSource, live_endpoint_of
from .model import Taxonomy


def source_of(taxonomy: Taxonomy) -> GraphSource:
    """The source a session's queries run on: its live endpoint when it has one, else the graph in memory."""
    live = live_endpoint_of(taxonomy)
    if live is None:
        return LocalSource(taxonomy)
    from .live_source import LiveSource  # noqa: PLC0415  # live_source imports the port module

    return LiveSource(live)
