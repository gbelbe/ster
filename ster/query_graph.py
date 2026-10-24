"""Running the query behind a graph view: on the session's own source, for a file and for a live endpoint alike.

The visualisations hold the drawing (:mod:`ster.viz_vowl`); running a CONSTRUCT or DESCRIBE belongs to the query side.
The session's source answers it, so the same query draws the same graph either way and a failure is told in the same
words (:mod:`ster.query_fault`). A file's graph is drawn whole, as asked; an endpoint's is cut at the row cap and says so.
"""

from __future__ import annotations

from typing import Any, Final

from .graph_source import source_of
from .query_fault import QUERY_ERROR, code_of
from .query_shaping import query_form

_GRAPH_FORMS: Final = ("CONSTRUCT", "DESCRIBE")


def graph_of_query(taxonomy: Any, sparql: str) -> dict:
    """The graph payload for the CONSTRUCT or DESCRIBE *sparql*; empty, with the reason, when it drew nothing."""
    from .viz_vowl._from_query import (  # noqa: PLC0415  # the visualisations import this module
        graph_from_rows,
        no_graph,
    )

    if query_form(sparql) not in _GRAPH_FORMS:
        return no_graph("The graph view draws a CONSTRUCT or DESCRIBE query.", QUERY_ERROR)
    # no window: a file answers whole, an endpoint's source cuts at its own row cap
    answer = source_of(taxonomy).run(sparql, None, None)
    if answer.result.error:
        return no_graph(answer.result.error, code_of(answer.result))
    graph = graph_from_rows(answer.page.rows, taxonomy)
    if answer.page.has_more:
        graph["truncated"] = True
    return graph
