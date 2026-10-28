"""The whole session as one graph, for the lookups the viz tools make."""

from __future__ import annotations

from typing import Any

from ..model import Taxonomy


def graph_for_locate(taxonomy: Taxonomy) -> Any:
    """The whole session as one graph, for geometry lookups.

    This used to re-parse the source files, because a rebuilt model dropped
    wgs:lat/long and every GeoSPARQL triple and a map fed from it found nothing
    to place. Residue and literal_values fixed that: the model now carries the
    arbitrary predicates it once lost, and ``full_graph_rdflib`` reproduces 22,543 of
    the retail ontology's 22,546 triples — the three it does not are a second
    file's ``owl:Ontology`` header, which no map draws.

    Reading the model rather than the disk means the map shows the session the
    user is in, not the last thing written, and it sees the statements a context
    file makes about entities the editable file defines. Those are merged into
    the model and are not recoverable by parsing either file alone.
    """
    from ..store import full_graph_rdflib  # noqa: PLC0415

    return full_graph_rdflib(taxonomy)
