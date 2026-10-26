"""The charts viz tool: offers a chart for a result that has a number to plot, and hosts the page that draws it."""

from __future__ import annotations

from html import escape
from pathlib import Path
from urllib.parse import urlencode

from ..result_profile import ResultProfile
from ..viz_tool import (
    PageHost,
    PageRequest,
    Sample,
    ToolSamples,
    ViewDescriptor,
    ViewOffer,
    ViewRequest,
)
from .choice import BAR, DONUT, GROUPED, KPI, LINE, SCATTER, STACKED, candidates

ASSETS = Path(__file__).parent / "assets"
NAME = "charts"
CHART = "chart"  # the kind of view this tool draws, and the parameter that picks the chart to start from
_KINDS = [KPI, LINE, BAR, DONUT, GROUPED, STACKED, SCATTER]
_NOTHING_TO_PLOT = (
    "no chart fits these columns: a chart needs a number to plot (a count, a total) "
    "beside a category or a date; run a query that groups and counts"
)
_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Charts</title>
<link rel="stylesheet" href="/views/charts/assets/charts.css">
</head>
<body class="{body}">
<main>
<h1 class="chrome">Charts</h1>
<div class="card"><div id="charts" data-query="{query}" data-chart="{chart}"></div></div>
<details class="chrome"><summary>Show query</summary><pre>{query}</pre></details>
</main>
<script src="/views/charts/assets/chart.umd.min.js"></script>
<script src="/views/charts/assets/charts_core.js"></script>
<script src="/views/charts/assets/charts.js"></script>
</body>
</html>
"""


class ChartsTool:
    """Bars, lines, doughnuts, scatter plots and key figures for rows that hold a measure."""

    descriptor = ViewDescriptor(
        name=NAME,
        kind=CHART,
        label="Charts",
        description="Draws a result as a chart: a key figure, a line, bars, a doughnut or a scatter plot.",
        parameters={
            "type": "object",
            "properties": {
                CHART: {
                    "type": "string",
                    "enum": _KINDS,
                    "description": "The chart to start from; by default the one that fits the result best.",
                }
            },
        },
    )

    def offer(self, profile: ResultProfile, request: ViewRequest) -> ViewOffer:
        """A link to the chart that fits best, or what a result needs to be charted."""
        fitting = candidates(profile)
        if not fitting:
            return ViewOffer.refusal(_NOTHING_TO_PLOT)
        best = next(c.kind for c in fitting if c.recommended)
        asked = request.options.get(CHART)
        chart = asked if asked in {c.kind for c in fitting} else best
        query = urlencode({"q": request.sparql, CHART: chart})
        return ViewOffer.link(
            f"{request.base_url.rstrip('/')}/views/{NAME}/?{query}", profile.row_count
        )

    def mount(self, host: PageHost) -> None:
        host.page("/", self._page)
        host.assets(ASSETS)

    @staticmethod
    def _page(request: PageRequest) -> str:
        return _PAGE.format(
            body="embed" if request.embed else "",
            query=escape(request.query.get("q", ""), quote=True),
            chart=escape(request.query.get(CHART, ""), quote=True),
        )

    def samples(self) -> ToolSamples:  # noqa: V105  # called by the conformance suite
        counts = Sample(
            "a count per category", ("brand", "n"), (("A", "30"), ("B", "13"), ("C", "4"))
        )
        names = Sample("names only", ("store",), (("A",), ("B",)))
        hostile = Sample("markup in cells", ("k", "n"), (('<script>alert("x")</script>', "1"),))
        return ToolSamples(shows=(counts,), does_not_show=(names,), hostile=(hostile,))
