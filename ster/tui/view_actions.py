"""Which of the editor's "open in a view" keys exist: the ones whose view the installed catalog offers.

The map, timeline and graph keys are bound whatever is installed; a key whose view is not on offer stands aside
(Textual hides it from the footer and the key does nothing), so an install with no viz shows no view entries.
"""

from __future__ import annotations

from typing import Final

from .view_catalog import current

# The action that opens each view, in the editor and in the query workspace, and the view's name in the catalog.
MAP: Final = "map"
TIMELINE: Final = "timeline"
GRAPH: Final = "graph"
VIEW_OF_ACTION: Final = {
    "open_map": MAP,
    "open_timeline": TIMELINE,
    MAP: MAP,
    TIMELINE: TIMELINE,
    GRAPH: GRAPH,
}


def is_offered(action: str) -> bool | None:
    """True when *action* opens a view the catalog offers, False when it does not, None when it opens no view."""
    view = VIEW_OF_ACTION.get(action)
    if view is None:
        return None
    return view in current().names()
