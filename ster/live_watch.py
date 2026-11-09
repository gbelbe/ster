"""Waiting for a long query without guessing: a healthy endpoint is given time, a saturated one is not waited on.

A query that takes more than a minute is either heavy and working, or stuck behind work the endpoint never finished.
A fixed wait cannot tell them apart: it cancels the heavy query that would have answered, and it holds a call for a
minute on an endpoint that is already sinking. While a query runs, :func:`run` asks the endpoint one trivial question
(``ASK {}``: it reads no data, so it is cheap on any store, a federation or a virtual graph included) at a steady interval. A canary that is answered
says the endpoint copes and the query is merely heavy, so the wait goes on up to a ceiling; one that is not says the
endpoint is saturated, and the wait ends there with a message that names it.

Only standard SPARQL is used, so it works with any endpoint. ``ASK {}`` shows that the endpoint's front door answers,
not that the sources behind it do: where that matters, ``canary_query`` in ``endpoint.json`` names a question that
touches them (``ASK { <a known IRI> ?p ?o }``). It cannot stop a query the endpoint keeps running: for
that, the store's own limit (GraphDB's repository ``query-timeout``, Fuseki's ``timeout``) is the control.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Final

from . import sparql_endpoint as endpoint
from .sparql_endpoint import EndpointSource

CANARY_EVERY_S: Final = 15.0  # a query running this long is checked on, and again at each interval
CANARY_WAIT_S: Final = 10.0  # a store that copes answers a trivial ASK in far less
CEILING_S: Final = 300.0  # the longest a query is allowed, however healthy the endpoint
_CANARY: Final = "ASK {}"
_CANARY_KEY: Final = "canary_query"
_STORE_ADVICE: Final = "A limit set on the store itself (GraphDB: the repository's query-timeout) is what stops a query for good."


class EndpointBusy(endpoint.EndpointTimeout):
    """A query was given up on because the endpoint could not answer a trivial one while it ran."""


class QueryTooHeavy(endpoint.EndpointTimeout):
    """A query ran to the ceiling while the endpoint stayed responsive: the query is the problem, not the endpoint."""


def canary_query() -> str:
    """The trivial question asked while a query runs: the one named in ``endpoint.json``, else ``ASK {}``."""
    named = endpoint.saved_setting(_CANARY_KEY)
    return named.strip() if isinstance(named, str) and named.strip() else _CANARY


def responsive(source: EndpointSource, wait_s: float | None = None) -> bool:
    """True when *source* answers one trivial question within *wait_s* (:data:`CANARY_WAIT_S` if not given).

    Only silence counts against it: a refused login or a server error is an endpoint that answers.
    """
    try:
        endpoint.query(source, canary_query(), CANARY_WAIT_S if wait_s is None else wait_s)
    except (endpoint.EndpointTimeout, endpoint.EndpointUnreachable):
        return False
    except endpoint.EndpointError:
        return True
    return True


class _Outcome:
    """What a call running in its own thread ended with."""

    def __init__(self) -> None:
        self.done = threading.Event()
        self.value: object = None
        self.error: Exception | None = None

    def start(self, call: Callable[[float], object], wait_s: float) -> None:
        def work() -> None:
            try:
                self.value = call(wait_s)
            except Exception as exc:  # noqa: BLE001  # handed to the caller, who raises it
                self.error = exc
            finally:
                self.done.set()

        threading.Thread(target=work, daemon=True, name="ster-live-query").start()


def run[T](source: EndpointSource, call: Callable[[float], T]) -> T:
    """The result of *call*, given up to :data:`CEILING_S` while the endpoint answers a canary at each interval.

    *call* takes the wait it may use. Raises :class:`EndpointBusy` when a canary is not answered and
    :class:`QueryTooHeavy` at the ceiling; whatever *call* raises is raised as it is.
    """
    outcome = _Outcome()
    outcome.start(call, call_wait_s())  # the ceiling is reached first, and is ours to name
    started = time.monotonic()
    while not outcome.done.wait(CANARY_EVERY_S):
        elapsed = time.monotonic() - started
        if elapsed >= CEILING_S:
            raise QueryTooHeavy(_too_heavy(source))
        if not responsive(source):
            raise EndpointBusy(_busy(source, elapsed))
    if outcome.error is not None:
        raise outcome.error
    return outcome.value  # type: ignore[return-value]


def call_wait_s() -> float:
    """The wait a patient call is itself given: a little past the ceiling, which :func:`run` names first."""
    return CEILING_S + CANARY_WAIT_S


def _busy(source: EndpointSource, elapsed: float) -> str:
    return (
        f"{source.shown} is saturated: it did not answer a trivial test query within {CANARY_WAIT_S:g} s "
        f"while your query had been running for {elapsed:.0f} s. Stopped waiting; the endpoint may still be "
        f"working on it. Do not retry now: ask the user, or try again later with a smaller question. {_STORE_ADVICE}"
    )


def _too_heavy(source: EndpointSource) -> str:
    return (
        f"The query was still running on {source.shown} after {CEILING_S:g} s, while the endpoint kept answering "
        "other questions: it is too heavy for this graph. Narrow it (a LIMIT, a more specific pattern, no FILTER "
        f"over every instance of a large class). {_STORE_ADVICE}"
    )
