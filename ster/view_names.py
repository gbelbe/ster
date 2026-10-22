"""The names of ster's own views, apart from the code that builds their links.

A caller that only needs to *name* a view (the MCP tool that opens one, its schema) imports these and not
:mod:`ster.view_links`, so naming a view drags in none of the code that decides whether one can be drawn.
"""

from __future__ import annotations

from typing import Final

MAP: Final = "map"
GRAPH: Final = "graph"
TIMELINE: Final = "timeline"
VIEWS: Final = (GRAPH, MAP, TIMELINE)
"""Every view, sorted: ``ster.view_links`` has a row for each, and a test keeps the two in step."""
