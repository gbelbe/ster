"""The notice a ster web page shows when ster reloaded the ontology after another program changed a file.

Every page the server serves carries one small script (``assets/reload_notice.js``): it listens to the server's
event stream and, when the event names changed files, says so. A page that redraws itself says it is up to date; a
page that keeps what it drew offers to reload.
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path

_SCRIPT = Path(__file__).parent / "assets" / "reload_notice.js"
_BODY_END = "</body>"


@cache
def _source() -> str:
    return _SCRIPT.read_text(encoding="utf-8")


def script_tag(token: str, *, live: bool) -> str:
    """The ``<script>`` block for a page called with *token*; *live* is true when the page redraws itself."""
    config = json.dumps({"token": token, "live": live}).replace("<", "\\u003c")
    return f"<script>globalThis.__STER_RELOAD__={config};</script><script>{_source()}</script>"


def with_notice(page: str, token: str, *, live: bool) -> str:
    """*page* with the notice before its closing ``</body>`` (at the end when it has none); unchanged without a *token*."""
    if not token:
        return page
    tag = script_tag(token, live=live)
    end = page.lower().rfind(_BODY_END)
    if end < 0:
        return page + tag
    return page[:end] + tag + page[end:]
