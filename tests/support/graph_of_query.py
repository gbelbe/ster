"""What a graph is drawn from, as the browser asks for it: the session's own source runs the query, the graph tool
shapes the rows.

The graph page runs a CONSTRUCT or DESCRIBE through the server's query route (the session's source: a file here, an
endpoint on a live session, capped and guarded alike) and posts the rows to the graph tool's payload route. Tests of
what that comes to, for a file and for an endpoint, ask for it here instead of through a browser.
"""

from __future__ import annotations

from typing import Any

from ster.graph_source import source_of
from ster.query_fault import code_of
from ster.store import full_graph_rdflib
from ster.viz_graph.payload import graph_from_rows, no_graph


def graph_from_query(taxonomy: Any, sparql: str) -> dict[str, Any]:
    """The payload the graph page draws for *sparql* on *taxonomy*; empty, with the reason, when it drew nothing."""
    answer = source_of(taxonomy).run(sparql, None, None)
    if answer.result.error:
        return no_graph(answer.result.error, code_of(answer.result))
    payload = graph_from_rows(answer.page.rows, full_graph_rdflib(taxonomy))
    if answer.page.has_more:
        payload["truncated"] = True
    return payload
