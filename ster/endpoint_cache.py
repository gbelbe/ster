"""The saved copy of an endpoint's graph: what was fetched, when, and how it compares with the endpoint now.

Each copy is a folder under ``~/.cache/ster/endpoints/<key>/`` holding ``snapshot.ttl`` (the bytes the endpoint
answered) and ``meta.json`` (endpoint, graph, when, how many triples, whether the limit cut it short). The key
hashes the endpoint, graph and query, so two graphs of one endpoint never share a copy. A copy counts only once
``meta.json`` is there, and it is written last. Everything here is best-effort: a cache that cannot be written
must never stop a load.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from . import paths

CACHE_DIR = paths.cache_dir() / "endpoints"
MAX_COPIES: Final = 5
_SNAPSHOT: Final = "snapshot.ttl"
_META: Final = "meta.json"
_ENCODING: Final = "utf-8"
_MINUTE: Final = 60
_HOUR: Final = 60 * _MINUTE
_DAY: Final = 24 * _HOUR


@dataclass(frozen=True)
class SavedCopy:
    """A saved fetch: where it lives and what it was."""

    directory: Path
    endpoint: str
    graph: str | None
    fetched_at: datetime
    triples: int
    truncated: bool
    limit: int | None


def _shown(url: str) -> str:
    from .sparql_endpoint import display_url  # noqa: PLC0415 — it imports this module

    return display_url(url)


def key_for(url: str, graph: str | None, query: str | None) -> str:
    """A short stable name for this endpoint, graph and query; credentials and tokens are not part of it."""
    text = "\n".join((_shown(url), graph or "", query or ""))
    return hashlib.sha256(text.encode(_ENCODING)).hexdigest()[:16]


@dataclass(frozen=True)
class Fetched:
    """What one fetch of an endpoint gave, besides the bytes: the scope asked, how many triples, and when."""

    url: str
    graph: str | None
    query: str | None
    triples: int
    truncated: bool
    limit: int | None
    when: datetime


def store(fetched: Fetched, data: bytes) -> None:
    """Save *data* as the copy for this endpoint and scope, replacing the previous one. Best-effort."""
    directory = CACHE_DIR / key_for(fetched.url, fetched.graph, fetched.query)
    meta = {
        "endpoint": _shown(fetched.url),
        "graph": fetched.graph,
        "fetched_at": fetched.when.isoformat(),
        "triples": fetched.triples,
        "truncated": fetched.truncated,
        "limit": fetched.limit,
    }
    try:
        directory.mkdir(parents=True, exist_ok=True)
        (directory / _META).unlink(missing_ok=True)  # no meta, no copy, while the data is rewritten
        (directory / _SNAPSHOT).write_bytes(data)
        (directory / _META).write_text(json.dumps(meta), encoding=_ENCODING)
        _prune()
    except OSError:
        pass


def _meta_of(directory: Path) -> SavedCopy | None:
    try:
        meta = json.loads((directory / _META).read_text(encoding=_ENCODING))
        if not (directory / _SNAPSHOT).is_file():
            return None
        return SavedCopy(
            directory,
            str(meta["endpoint"]),
            meta.get("graph"),
            datetime.fromisoformat(meta["fetched_at"]).astimezone(UTC),
            int(meta["triples"]),
            bool(meta.get("truncated", False)),
            meta.get("limit"),
        )
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def lookup(url: str, graph: str | None, query: str | None) -> SavedCopy | None:
    """The saved copy for this endpoint and scope, or None when there is none or it is damaged."""
    return _meta_of(CACHE_DIR / key_for(url, graph, query))


def read(copy: SavedCopy) -> bytes:
    """The bytes the endpoint answered when *copy* was made."""
    return (copy.directory / _SNAPSHOT).read_bytes()


def usable(copy: SavedCopy, limit: int | None) -> bool:
    """Whether *copy* can stand in for a read with this *limit*: it was complete, or cut at the same limit."""
    return not copy.truncated or copy.limit == limit


def _prune() -> None:
    copies = [c for c in (_meta_of(d) for d in CACHE_DIR.iterdir() if d.is_dir()) if c is not None]
    copies.sort(key=lambda c: c.fetched_at, reverse=True)
    for stale in copies[MAX_COPIES:]:
        shutil.rmtree(stale.directory, ignore_errors=True)


def age_text(fetched_at: datetime, now: datetime) -> str:
    """How long ago, in the two units that matter: ``2 days 3 h``, ``5 h 10 min``, ``5 min``."""
    seconds = max(0, int((now - fetched_at).total_seconds()))
    days, rest = divmod(seconds, _DAY)
    hours, rest = divmod(rest, _HOUR)
    minutes = rest // _MINUTE
    if days:
        return f"{days} {'day' if days == 1 else 'days'} {hours} h"
    if hours:
        return f"{hours} h {minutes} min"
    return f"{minutes} min" if minutes else "less than a minute"


def delta_text(now_size: int | None, saved: int) -> str:
    """The endpoint's size now, against the *saved* copy's: ``+1,240 triples``, ``no change in size``…"""
    if now_size is None:
        return "The endpoint's current size is unknown."
    change = now_size - saved
    if change == 0:
        return f"The endpoint holds {now_size:,} triples: no change in size."
    return f"The endpoint holds {now_size:,} triples now ({change:+,} triples)."
