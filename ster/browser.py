"""Open a URL in the system browser: the one place ster touches ``webbrowser``.

Both front-ends (the TUI, the CLI) and the MCP layer open links, and none of them should import another to
do it. Tests replace this seam and nothing else.
"""

from __future__ import annotations

import webbrowser


def open_in_browser(url: str) -> bool:
    """Open *url* in the system browser; False when there is none to open."""
    return bool(webbrowser.open(url))
