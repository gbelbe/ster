"""Claiming the server's port goes through the viewer server, in the port's own terms."""

from __future__ import annotations

from pathlib import Path

import ster.viz_vowl as vowl
from ster.core.ports import PORT_BLOCKED, PORT_FREE, PORT_REUSE, PortClaim
from ster.tui.viewer_server import NoViewerServer
from ster.viewer_server import ApiServerViewer
from ster.viz_vowl._claim import BLOCKED, FREE, REUSE, Claim

FILE = Path("zoo.ttl")
URL = "http://127.0.0.1:8765"
CLAIM_PORT = "claim_port"  # the function of the visualisation these tests stand in for
WHY = "the ster server on port 8765 is serving another.ttl and was left running."


def _never(_question: str) -> bool:
    return False


def test_the_port_names_its_outcomes_as_the_claim_does() -> None:
    assert (PORT_FREE, PORT_REUSE, PORT_BLOCKED) == (FREE, REUSE, BLOCKED)


def test_a_server_that_is_not_there_leaves_the_port_free() -> None:
    assert NoViewerServer().claim(FILE, confirm=_never) == PortClaim(PORT_FREE)


def test_the_real_server_passes_the_file_and_the_confirm_to_the_claim(monkeypatch) -> None:
    seen: dict = {}

    def fake(path, confirm=None, **_options):
        seen.update(path=path, confirm=confirm)
        return Claim(REUSE, url=URL)

    monkeypatch.setattr(vowl, CLAIM_PORT, fake)

    claim = ApiServerViewer().claim(FILE, confirm=_never)

    assert claim == PortClaim(PORT_REUSE, "", URL)
    assert seen == {"path": FILE, "confirm": _never}


def test_a_blocked_claim_carries_its_reason(monkeypatch) -> None:
    monkeypatch.setattr(vowl, CLAIM_PORT, lambda *_a, **_k: Claim(BLOCKED, WHY))

    assert ApiServerViewer().claim(None) == PortClaim(PORT_BLOCKED, WHY, "")


def test_a_claim_with_no_confirm_asks_nothing(monkeypatch) -> None:
    seen: dict = {}
    monkeypatch.setattr(
        vowl, "claim_port", lambda path, confirm=None, **_o: seen.update(c=confirm) or Claim(FREE)
    )

    ApiServerViewer().claim(FILE)

    assert seen["c"] is None
