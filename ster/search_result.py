"""What a search gave back, in the one shape a file and an endpoint share."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class SearchResult:
    """The hits of a search, and what was searched: a search that found nothing in a part is not a search that
    found nothing."""

    hits: list[dict[str, Any]]
    mode: str
    searched: list[str]
    complete: bool
    not_read: list[dict[str, str]] = field(default_factory=list)
    did_you_mean: list[str] = field(
        default_factory=list
    )  # declared names close to a query that found nothing

    def as_dict(self) -> dict[str, Any]:
        answer: dict[str, Any] = {
            "results": self.hits,
            "mode": self.mode,
            "searched": self.searched,
            "complete": self.complete,
            "not_read": self.not_read,
        }
        if self.did_you_mean:
            answer["did_you_mean"] = self.did_you_mean
        return answer
