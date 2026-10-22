"""A prefix chosen by ster for a namespace nobody gave one.

An endpoint that holds no prefixes leaves every name of its own ontology to be written as a full ``<iri>``, and a
vocabulary repeats that address hundreds of times. A namespace written more than once gets a short prefix, ``ster_``
and the initials of its last segment, so a reader can tell it was chosen here and not by the endpoint. The name
depends only on the namespace, never on the order the names came in: a prefix an agent has used keeps its meaning
when the reading is refreshed.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Final

MARK: Final = "ster_"  # what says a prefix was chosen here
MIN_USES: Final = 2  # a namespace written once is not shortened by a prefix
SLUG_MAX: Final = 8  # the longest single-word slug kept whole
_WEB: Final = re.compile(r"https?://", re.IGNORECASE)
_WORDS: Final = re.compile(r"[A-Za-z0-9]+")


def namespace_of(iri: str) -> str:
    """What comes before the local part of *iri*: up to the last ``#``, else up to the last ``/``."""
    if "#" in iri:
        return iri.rsplit("#", 1)[0] + "#"
    return iri.rsplit("/", 1)[0] + "/"


def _slug(namespace: str) -> str:
    """The initials of the words of the last segment of *namespace*, or the segment itself when it is one word."""
    segment = namespace.rstrip("#/").rsplit("/", 1)[-1]
    words = [word.lower() for word in _WORDS.findall(segment)]
    if not words:
        return "ns"
    return "".join(word[0] for word in words) if len(words) > 1 else words[0][:SLUG_MAX]


def _free(name: str, taken: set[str]) -> str:
    """*name*, or *name* with the smallest number from 2 that makes it a name nobody has."""
    candidate, number = name, 2
    while candidate in taken:
        candidate, number = f"{name}{number}", number + 1
    return candidate


def generated_prefixes(iris: Iterable[str], bound: Mapping[str, str]) -> dict[str, str]:
    """The prefixes to give to the namespaces of *iris* that are written at least :data:`MIN_USES` times and have none.

    *bound* maps the prefixes already in use to their namespaces: those namespaces are left alone, and those names
    are not taken again.
    """
    uses = Counter(namespace_of(iri) for iri in iris if _WEB.match(iri))
    unbound = set(bound.values())
    taken = set(bound)
    made: dict[str, str] = {}
    for namespace, count in sorted(uses.items(), key=lambda item: (-item[1], item[0])):
        if count < MIN_USES or namespace in unbound:
            continue
        name = _free(f"{MARK}{_slug(namespace)}", taken)
        taken.add(name)
        made[name] = namespace
    return made
