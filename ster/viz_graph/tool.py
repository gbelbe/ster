"""The graph viz tool: a link for CONSTRUCT and DESCRIBE results, the page that draws them, and its data route."""

from __future__ import annotations

from collections.abc import Mapping
from html import escape
from pathlib import Path
from typing import Any, Final
from urllib.parse import urlencode

from ..result_profile import GRAPH_QUERY_TYPES, ResultProfile
from ..viz_tool import (
    ApiRequest,
    DataAccess,
    PageHost,
    PageRequest,
    Sample,
    ToolSamples,
    ViewDescriptor,
    ViewOffer,
    ViewRefused,
    ViewRequest,
)
from .payload import graph_from_rows, no_graph

ASSETS = Path(__file__).parent / "assets"
NAME: Final = "graph"
PAYLOAD: Final = "/payload"
QUERY_ERROR: Final = "query_error"  # the code the query route gives a query it cannot run
_UNPROCESSABLE: Final = 422
DEFAULT_QUERY: Final = "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o } LIMIT 200"
_NOT_TRIPLES = "the graph view draws a CONSTRUCT or DESCRIBE query: its rows are triples; a SELECT returns columns"
_NO_TRIPLES = "the query produced no triples — loosen its WHERE clause"
_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Graph</title>
<link rel="stylesheet" href="/views/graph/assets/graph.css">
</head>
<body class="{body}">
<header class="chrome">
<h1>Graph</h1>
<div class="bar">
<textarea id="query" spellcheck="false" aria-label="Query">{query}</textarea>
<button id="run" type="button">Run</button>
<input id="find" type="search" placeholder="Find a node" aria-label="Find a node">
</div>
<div id="status" role="status"></div>
</header>
<main class="stage" id="graph" data-payload-url="/views/graph/api/payload">
<div id="cy"></div>
<aside id="detail" class="chrome"></aside>
</main>
<script src="/views/graph/assets/cytoscape.min.js"></script>
<script src="/views/graph/assets/graph.js"></script>
</body>
</html>
"""


class GraphTool:
    """Draws the triples of a CONSTRUCT or DESCRIBE result as nodes and edges; it reads and never edits."""

    descriptor = ViewDescriptor(
        name=NAME,
        kind="graph",
        label="Graph",
        description="Draws a CONSTRUCT or DESCRIBE result as a graph of nodes and edges.",
        parameters={"type": "object", "properties": {}},
    )

    def offer(self, profile: ResultProfile, request: ViewRequest) -> ViewOffer:
        """A link when the result is triples, else what would make it so."""
        if profile.query_type not in GRAPH_QUERY_TYPES:
            return ViewOffer.refusal(_NOT_TRIPLES)
        if not profile.is_graph_shaped:
            return ViewOffer.refusal(_NO_TRIPLES)
        query = urlencode({"q": request.sparql})
        return ViewOffer.link(
            f"{request.base_url.rstrip('/')}/views/{NAME}/?{query}", profile.row_count
        )

    def mount(self, host: PageHost) -> None:
        host.page("/", self._page)
        host.assets(ASSETS)
        host.api(PAYLOAD, self._payload)

    @staticmethod
    def _page(request: PageRequest) -> str:
        return _PAGE.format(
            body="embed" if request.embed else "",
            query=escape(request.query.get("q", "") or DEFAULT_QUERY, quote=True),
        )

    @staticmethod
    def _payload(request: ApiRequest, data: DataAccess) -> Mapping[str, Any]:
        """The nodes and edges of the triples in the body, with unnamed nodes named from the session's graph."""
        body = request.body
        rows = body.get("rows", [])
        if not (isinstance(rows, list) and all(isinstance(row, list) for row in rows)):
            raise ViewRefused("rows must be a list of rows", _UNPROCESSABLE)
        if body.get("query_type") not in GRAPH_QUERY_TYPES:
            return no_graph(_NOT_TRIPLES, QUERY_ERROR)
        payload = graph_from_rows(rows, data.graph())
        if body.get("truncated"):
            payload["truncated"] = True
        return payload

    def samples(self) -> ToolSamples:  # noqa: V105  # called by the conformance suite
        triples = Sample(
            "triples",
            ("triple",),
            (
                ("<https://example.org/a> <https://example.org/knows> <https://example.org/b>",),
                ('<https://example.org/a> <http://www.w3.org/2000/01/rdf-schema#label> "A"',),
            ),
            "CONSTRUCT",
        )
        rows = Sample("rows", ("store", "n"), (("A", "3"), ("B", "4")))
        hostile = Sample(
            "markup in a triple",
            ("triple",),
            (('<https://example.org/a> <https://example.org/p> "<script>alert(1)</script>"',),),
            "CONSTRUCT",
        )
        return ToolSamples(shows=(triples,), does_not_show=(rows,), hostile=(hostile,))
