"""The overview of a live session: what its endpoint declares, and no claim about what was not measured.

Built from the facts the vocabulary reads (one reading of the endpoint, not two), so a count here is the length of
a list there. What was not asked, or could not be read, is ``null`` and is named in ``not_measured``; what was
read in part is told with ``counts_at_least``. Nothing is counted at the endpoint: that is a scan of the store.
"""

from __future__ import annotations

from typing import Any, Final

from .graph_overview import SERVER_STARTED
from .live_facts import CLASSES_PART, HEADER_PART, SCHEMES_PART, LiveFacts
from .live_vocabulary import CLASS_CAP

_UNMEASURED: Final = (
    "counts.concepts",
    "counts.individuals",
    "counts.properties",
    "graph.triples",
    "graph.fingerprint",
)
_PART_OF_FIGURE: Final = {
    CLASSES_PART: "counts.classes",
    SCHEMES_PART: "counts.schemes",
    HEADER_PART: "ontology_uri",
}


def live_overview(facts: LiveFacts) -> dict[str, Any]:
    """The overview a live session gives, from what its endpoint answered."""
    unread = {part for part, _reason in facts.not_read}
    schemes = facts.schemes or []
    at_least = ["classes"] if facts.classes is not None and len(facts.classes) >= CLASS_CAP else []
    overview: dict[str, Any] = {
        "ontology_uri": facts.ontology,
        "title": None,
        "file": None,
        "graph": {"triples": None, "fingerprint": None},
        "server": {"started": SERVER_STARTED},
        "counts": {
            "schemes": None if facts.schemes is None else len(schemes),
            "concepts": None,
            "classes": None if facts.classes is None else len(facts.classes),
            "individuals": None,
            "properties": None,
        },
        "schemes": [{"uri": uri, "label": _local_name(uri)} for uri in schemes],
        "languages": [],
        "not_measured": [
            *_UNMEASURED,
            *(_PART_OF_FIGURE[part] for part in _PART_OF_FIGURE if part in unread),
        ],
        "schema": _schema_report(facts),
    }
    if at_least:
        overview["counts_at_least"] = at_least
    return overview


def _local_name(uri: str) -> str:
    return uri.rsplit("#", 1)[-1].rsplit("/", 1)[-1]


def _schema_report(facts: LiveFacts) -> dict[str, Any]:
    """Which parts of the endpoint the figures above were counted from, and what that means for them."""
    report: dict[str, Any] = {
        "complete": not facts.not_read,
        "read": facts.read,
        "missing": [{"part": part, "reason": reason} for part, reason in facts.not_read],
    }
    if facts.not_read:
        report["message"] = (
            "Part of the endpoint could not be read, so the figures above that depend on it are unknown "
            "(a zero is not a measure of the endpoint). Ask run_sparql for what you need."
        )
    return report
