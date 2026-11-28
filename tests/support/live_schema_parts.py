"""Helpers shared by the tests of live schema parts (moved out of test_live_schema_parts.py, which other tests imported as a library)."""

from __future__ import annotations

import threading
import time
from types import SimpleNamespace

from rdflib.namespace import OWL, RDF

from tests.support.fake_endpoint import FakeEndpoint
from tests.support.live_session import SCHEMA_TTL

INFLIGHT = "inflight"

# A part that never answers in time sleeps SLOW; the budget leaves the others BRIEF_BUDGET to answer. Both are long
# enough that a loaded machine (parallel workers) still lets the others answer inside the budget.
SLOW = 2.0
MOMENT = 0.1  # "takes a moment": long enough for questions to overlap, no longer


BRIEF_BUDGET = 1.0


def a_budget_only_the_hanging_part_can_spend(monkeypatch) -> None:  # noqa: ANN001
    """Give the schema read a brief budget that a loaded machine cannot make the other parts lose.

    The budget is shared by every part and counted on the clock: left running, the seven parts that do answer race
    it, and a busy machine loses. Frozen, each part has the whole budget to itself, so only the one that hangs
    runs out of it."""
    from ster import live_schema  # noqa: PLC0415

    monkeypatch.setattr(live_schema, "SCHEMA_BUDGET_S", BRIEF_BUDGET)
    monkeypatch.setattr(live_schema, "time", SimpleNamespace(monotonic=lambda: 0.0))


def _kind_of(query: str) -> str:
    for term in (RDF.Property, OWL.Class, OWL.ObjectProperty):
        if f"<{term}>" in query:
            return str(term)
    return ""


def _serve(reply=None, *, slow_for=(), refuse_for=(), tracker=None, lag=SLOW) -> FakeEndpoint:
    """An endpoint answering every part with the schema, but slow (by *lag*) or refusing for the kinds named."""
    lock = threading.Lock()

    def answer(query: str):
        kind = _kind_of(query)
        if tracker is not None:
            with lock:
                tracker[INFLIGHT] += 1
                tracker["peak"] = max(tracker["peak"], tracker[INFLIGHT])
        try:
            if kind in slow_for:
                time.sleep(lag)
            if kind in refuse_for:
                return 401, "text/plain", b"no"
            return 200, "text/turtle", SCHEMA_TTL
        finally:
            if tracker is not None:
                with lock:
                    tracker[INFLIGHT] -= 1

    return FakeEndpoint(reply or answer, threaded=True)
