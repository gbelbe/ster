"""Result rows that name entities without pointing at them: how many of those names the timeline can date."""

from __future__ import annotations

import rdflib

from ..viz_shared import entities_named
from .time_shapes import timeline_items


def dated_named(
    graph: rdflib.Graph, labels: list[str], after: str | None, before: str | None
) -> int:
    """How many entities named by *labels* carry a moment on the timeline."""
    items = timeline_items(graph, entities_named(graph, labels), after, before)
    return len({item["uri"] for item in items})
