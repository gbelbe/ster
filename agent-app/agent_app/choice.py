"""Which agent answers: the project's own pick, else the user's global default, else the environment's.

Two small JSON files hold the pick, both ``{"agent": "<recipe file>"}``: one per project (written by the agent page)
and one for the user (``~/.config/ster/agent.json``, written by ster's config menu). The project's wins, so a project
can differ from the default. The package reads and writes them itself, so it keeps working when it lives elsewhere.
"""

from __future__ import annotations

import json
from pathlib import Path

GLOBAL_FILE = Path.home() / ".config" / "ster" / "agent.json"


def read(path: Path | None) -> str | None:
    """The agent named in *path*, or None when there is no file, it is unreadable, or it names nothing."""
    if path is None:
        return None
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    name = data.get("agent") if isinstance(data, dict) else None
    return name if isinstance(name, str) and name else None


def write(path: Path, name: str | None) -> None:
    """Record *name* in *path*; None removes the pick (back to automatic)."""
    if name is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"agent": name}))


def global_choice() -> str | None:
    return read(GLOBAL_FILE)


def set_global(name: str | None) -> None:
    write(GLOBAL_FILE, name)


def resolve(project_file: Path | None, default: str | None) -> str | None:
    """The recipe asked for: the project's pick, else the global one, else *default* (e.g. ASK_RECIPE)."""
    return read(project_file) or global_choice() or default
