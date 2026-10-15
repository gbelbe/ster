"""The login and password kept for a SPARQL endpoint, and the Basic header made from them.

Kept apart from ``endpoint.json`` (limit, history) because this file holds a secret: it is
created readable by its owner only, lives under ``~/.config`` — outside any git checkout —
and its name is gitignored as a second line of defence. Best-effort: a store that cannot be
read or written is treated as empty, never as an error.
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from typing import Final

_ENCODING: Final = "utf-8"
_FILE = Path.home() / ".config" / "ster" / "endpoint_credentials.json"
_OWNER_ONLY: Final = 0o600
_LOGIN_AND_PASSWORD: Final = 2  # an entry is [login, password]


def basic_value(login: str, password: str) -> str:
    """The value of an ``Authorization`` header for HTTP Basic authentication."""
    token = base64.b64encode(f"{login}:{password}".encode(_ENCODING)).decode("ascii")
    return f"Basic {token}"


def _read() -> dict:
    try:
        data = json.loads(_FILE.read_text(encoding=_ENCODING))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def saved(url: str) -> tuple[str, str] | None:
    """The (login, password) remembered for *url* (as ``display_url`` shows it), if any."""
    entry = _read().get(url)
    if (
        isinstance(entry, list)
        and len(entry) == _LOGIN_AND_PASSWORD
        and all(isinstance(x, str) for x in entry)
    ):
        return entry[0], entry[1]
    return None


def remember(url: str, login: str, password: str) -> None:
    """Keep *login* and *password* for *url*, readable by the owner only. Best-effort."""
    data = {**_read(), url: [login, password]}
    try:
        _FILE.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, _OWNER_ONLY)
        with os.fdopen(fd, "w", encoding=_ENCODING) as handle:
            handle.write(json.dumps(data))
        _FILE.chmod(_OWNER_ONLY)  # the mode above is ignored when the file already existed
    except OSError:
        pass
