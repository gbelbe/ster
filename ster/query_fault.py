"""Why a query gave no rows, and how that is told: one description for every kind of query, local or live.

A :class:`Failure` is the code an agent can branch on, the message, any detail, and whether the run had started.
This module is what local and live have in common: the codes, a result turned into a failure, a failure turned into
the answer an agent reads. What only an endpoint has (a breaker, a server's own errors) is in :mod:`ster.live_guard`,
which produces the same failures. A query kind that needs a new way to fail adds it here or there, once.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from .sparql_query import QueryResult

READ_ONLY: Final = "read_only"
QUERY_ERROR: Final = "query_error"
TIMEOUT: Final = "timeout"
ENDPOINT_OVERLOADED: Final = "endpoint_overloaded"
# Refused before it was run: there is no duration worth recording.
_NEVER_RAN: Final = frozenset({READ_ONLY, ENDPOINT_OVERLOADED})


@dataclass(frozen=True)
class Failure:
    """Why a run ended badly: the code an agent can branch on, the message, and whatever else is known.

    *timed* says the run had started executing, so its duration is worth recording.
    """

    code: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)
    timed: bool = False


def failure(code: str, message: str, details: dict[str, Any] | None = None) -> Failure:
    """The failure with *code*: timed unless the query was refused before it ran."""
    return Failure(code, message, details or {}, timed=code not in _NEVER_RAN)


def code_of(result: QueryResult) -> str:
    """What an errored *result* is called: the code it states, else out of time, else simply wrong."""
    return result.code or (TIMEOUT if result.timed_out else QUERY_ERROR)


def fault_of_result(result: QueryResult) -> Failure | None:
    """The failure *result* ended in; None when it has no error."""
    return failure(code_of(result), result.error) if result.error else None


def payload_of(fault: Failure) -> dict[str, Any]:
    """The answer an agent is handed for *fault*: its code, its message and its details."""
    return {"error": fault.code, "message": fault.message, **fault.details}
