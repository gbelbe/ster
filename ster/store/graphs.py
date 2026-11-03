"""The graph builder of :class:`~ster.core.ports.TaxonomyGraphs`: the taxonomy as an rdflib graph."""

from __future__ import annotations

from typing import Any

from ..model import Taxonomy


class StoreGraphs:
    """Graphs built by :mod:`ster.store`: the model as it stands, or the session with its context files."""

    def graph(self, taxonomy: Taxonomy) -> Any:
        from .. import store  # noqa: PLC0415  # looked up per call, as in the file repository

        return store.taxonomy_to_graph(taxonomy)

    def full_graph(self, taxonomy: Taxonomy) -> Any:
        from .. import store  # noqa: PLC0415  # looked up per call, as in the file repository

        return store.full_graph_rdflib(taxonomy)
