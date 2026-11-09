"""Short waits for a test that needs a live query to run out of time without taking a minute (or five) to do it."""

from __future__ import annotations

import pytest

from ster import live_source, live_watch

HALF = 2


def short_live_waits(monkeypatch: pytest.MonkeyPatch, wait_s: float) -> None:
    """Make a live query's wait *wait_s*, with the canary and the ceiling of a patient wait scaled to it."""
    monkeypatch.setattr(live_source, "LIVE_TIMEOUT_S", wait_s)
    monkeypatch.setattr(live_watch, "CEILING_S", wait_s)
    monkeypatch.setattr(live_watch, "CANARY_EVERY_S", wait_s / HALF)
    monkeypatch.setattr(live_watch, "CANARY_WAIT_S", wait_s / HALF)
