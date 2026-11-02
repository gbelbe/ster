"""Validation for append-only query trace journals."""

from __future__ import annotations

from collections.abc import Iterable

from .model import Event

_RUN_STARTED = "run_started"
_TERMINAL_KINDS = frozenset({"run_completed", "run_failed"})


def validate_events(events: Iterable[Event]) -> list[str]:
    """Return stable validation errors; an empty list means the journal is valid."""
    items = list(events)
    if not items:
        return ["trace contains no events"]
    errors = _identity_errors(items)
    errors.extend(_lifecycle_errors(items))
    if len({event.event_id for event in items}) != len(items):
        errors.append("event IDs must be unique")
    return errors


def _identity_errors(items: list[Event]) -> list[str]:
    """Errors when events disagree on run, trace or sequence numbering."""
    errors: list[str] = []
    if len({event.run_id for event in items}) != 1:
        errors.append("trace contains multiple run IDs")
    if len({event.trace_id for event in items}) != 1:
        errors.append("trace contains multiple trace IDs")
    if [event.sequence for event in items] != list(range(1, len(items) + 1)):
        errors.append("event sequences must be contiguous starting at 1")
    return errors


def _lifecycle_errors(items: list[Event]) -> list[str]:
    """Errors when the run does not open once and close once, in order."""
    errors: list[str] = []
    if items[0].kind != _RUN_STARTED:
        errors.append("trace must start with run_started")
    if items[-1].kind not in _TERMINAL_KINDS:
        errors.append("trace must end with run_completed or run_failed")
    if sum(event.kind == _RUN_STARTED for event in items) != 1:
        errors.append("trace must contain exactly one run_started event")
    if sum(event.kind in _TERMINAL_KINDS for event in items) != 1:
        errors.append("trace must contain exactly one terminal event")
    return errors
