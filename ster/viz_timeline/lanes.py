"""The lanes and swimlanes a timeline's items fall in, with their counts."""

from __future__ import annotations

from typing import Any, Final

_LIT_LANE_LABEL: Final = "label"
_LIT_LANE_COUNT: Final = "count"


def lanes_of(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The lanes the items occupy, with their counts, for the filter row.

    Computed from the items rather than from the ontology's class list: a lane
    nothing falls into is a checkbox that does nothing, and the reader has no
    way of telling it from one whose items are hidden.
    """
    counts: dict[str, dict[str, Any]] = {}
    for item in items:
        lane = counts.setdefault(
            str(item["group"]),
            {"uri": item["group"], _LIT_LANE_LABEL: item["groupLabel"], _LIT_LANE_COUNT: 0},
        )
        lane[_LIT_LANE_COUNT] = int(lane[_LIT_LANE_COUNT]) + 1
    return sorted(counts.values(), key=lambda lane: str(lane[_LIT_LANE_LABEL]))


def swimlanes_of(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The swimlanes the items fall in, with their counts; empty when the page asked for none."""
    counts: dict[str, dict[str, Any]] = {}
    for item in items:
        if not item.get("swimlaneLabel"):
            return []
        lane = counts.setdefault(
            str(item["swimlane"]),
            {"uri": item["swimlane"], _LIT_LANE_LABEL: item["swimlaneLabel"], _LIT_LANE_COUNT: 0},
        )
        lane[_LIT_LANE_COUNT] = int(lane[_LIT_LANE_COUNT]) + 1
    return sorted(counts.values(), key=lambda lane: str(lane[_LIT_LANE_LABEL]).lower())
