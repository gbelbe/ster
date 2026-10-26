"""The MCP server runs with no view, no terminal editor and no web stack loaded: the profile of a query service."""

from __future__ import annotations

import subprocess
import sys

from ster import view_links, view_names

NOT_LOADED = (
    "ster.tui",
    "ster.nav",
    "ster.api",
    "ster.view_links",
    "ster.view_payload",
    "ster.viz_timeline.time_shapes",
    "ster.viz_timeline.time_results",
    "ster.viz_timeline.timeline_html",
    "ster.geo_",
    "ster.viz_vowl",
    "ster.viz_shared",
    "fastapi",
    "textual",
    "uvicorn",
)
PROBE = (
    "import sys, ster.mcp_server\n"
    f"bad = sorted(m for m in sys.modules if m.startswith({NOT_LOADED!r}) or m == 'ster.viz')\n"
    "print(','.join(bad))\n"
)


def test_importing_the_mcp_server_loads_no_view_editor_or_web_module():
    done = subprocess.run(
        [sys.executable, "-I", "-c", PROBE], capture_output=True, text=True, check=True
    )

    assert done.stdout.strip() == ""


def test_the_names_of_the_views_are_the_ones_view_links_builds():
    assert view_names.VIEWS == view_links.VIEWS
    assert (view_names.MAP, view_names.GRAPH, view_names.TIMELINE) == ("map", "graph", "timeline")
