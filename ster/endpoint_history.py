"""The list rules for the SPARQL endpoints that loaded properly: newest first, no repeats, ten at most."""

from __future__ import annotations

from typing import Final

MAX_ENTRIES: Final = 10


def entries(raw: object) -> list[str]:
    """The URLs in a stored *raw* list; anything that is not a non-blank string is dropped."""
    if not isinstance(raw, list):
        return []
    return [item.strip() for item in raw if isinstance(item, str) and item.strip()]


def bumped(history: list[str], url: str) -> list[str]:
    """*history* with *url* first (moved, not repeated), cut to the :data:`MAX_ENTRIES` latest."""
    return [url, *(item for item in history if item != url)][:MAX_ENTRIES]
