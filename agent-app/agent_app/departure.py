"""A page that ster started goes when ster does, so closing the terminal does not leave it running for days."""

from __future__ import annotations

GRACE_S = 90.0  # ster restarting, or a laptop waking up, must not take the page with it
CHECK_EVERY_S = 10.0


class Departure:
    """Decides when the page should quit: ster has been unreachable for *grace* seconds and no answer is running."""

    def __init__(self, grace: float = GRACE_S) -> None:
        self.grace = grace
        self._gone_since: float | None = None

    def should_quit(self, ster_up: bool, busy: bool, now: float) -> bool:
        if ster_up or busy:  # an answer in progress is never cut off, even without ster
            self._gone_since = None
            return False
        if self._gone_since is None:
            self._gone_since = now
        return now - self._gone_since >= self.grace
