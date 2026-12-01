"""Unit tests for the live-server port-conflict helpers in viz_vowl.

When the graph's live-server port is already taken, ster identifies the process
holding it (``port_holder``) and can gracefully free it (``free_port``) so the
TUI can reclaim it and open the graph — or, when it cannot, report clearly why
(see ``unavailable_reason``) rather than silently opening a degraded page.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

import ster.viz_vowl as vv

pytestmark = pytest.mark.server_own  # noqa: V107  # the subject is the real port lookup, which the autouse stand-in hides

# ── _listening_pid (lsof parsing) ───────────────────────────────────────────────


def test_listening_pid_parses_first_pid(monkeypatch) -> None:
    monkeypatch.setattr(
        vv._server.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout="60130\n")
    )
    assert vv._listening_pid(8765) == 60130


def test_listening_pid_none_when_port_free(monkeypatch) -> None:
    monkeypatch.setattr(vv._server.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout="\n"))
    assert vv._listening_pid(8765) is None


def test_listening_pid_none_when_lsof_missing(monkeypatch) -> None:
    def _raise(*a, **k):
        raise FileNotFoundError

    monkeypatch.setattr(vv._server.subprocess, "run", _raise)
    assert vv._listening_pid(8765) is None  # never raises — best-effort


# ── _process_name (ps lookup) ────────────────────────────────────────────────


def test_process_name_returns_the_command_line(monkeypatch) -> None:
    monkeypatch.setattr(
        vv._server.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout="ster show x.ttl\n")
    )
    assert vv._process_name(60130) == "ster show x.ttl"


def test_process_name_falls_back_to_pid_label_when_ps_fails(monkeypatch) -> None:
    def _raise(*a, **k):
        raise FileNotFoundError

    monkeypatch.setattr(vv._server.subprocess, "run", _raise)
    assert vv._process_name(60130) == "PID 60130"  # never raises — best-effort


# ── port_holder (compose pid + command) ─────────────────────────────────────────


def test_port_holder_returns_pid_and_command(monkeypatch) -> None:
    monkeypatch.setattr(vv._server, "_listening_pid", lambda port: 60130)
    monkeypatch.setattr(vv._server, "_process_name", lambda pid: "ster show x.ttl")
    assert vv.port_holder(host="127.0.0.1", port=8765) == (60130, "ster show x.ttl")


def test_port_holder_none_when_free(monkeypatch) -> None:
    monkeypatch.setattr(vv._server, "_listening_pid", lambda port: None)
    assert vv.port_holder(host="127.0.0.1", port=8765) is None


def test_port_holder_ignores_our_own_process(monkeypatch) -> None:
    """Regression: when the graph port is held by *this* process (an in-process server
    thread whose _api_app was reset), port_holder must return None — there is nothing
    foreign to reclaim. Otherwise the caller would 'free' the port by SIGTERM-ing our own
    PID, killing the TUI (terminal left in mouse-tracking mode → garbage on the screen)."""
    import os

    monkeypatch.setattr(vv._server, "_listening_pid", lambda port: os.getpid())
    assert vv.port_holder(host="127.0.0.1", port=8765) is None


# ── free_port (SIGTERM + wait for the port to free) ─────────────────────────────


def test_free_port_terminates_then_reports_free(monkeypatch) -> None:
    killed: list = []
    monkeypatch.setattr(vv._server.os, "kill", lambda pid, sig: killed.append((pid, sig)))
    frees = iter([False, True])  # busy on the first poll, free on the second
    monkeypatch.setattr(vv._server, "_port_is_free", lambda host, port: next(frees))
    assert vv.free_port(60130, host="127.0.0.1", port=8765, poll=0) is True
    assert killed == [(60130, vv._server.signal.SIGTERM)]


def test_free_port_false_when_it_never_frees(monkeypatch) -> None:
    monkeypatch.setattr(vv._server.os, "kill", lambda pid, sig: None)
    monkeypatch.setattr(vv._server, "_port_is_free", lambda host, port: False)
    assert vv.free_port(60130, host="127.0.0.1", port=8765, timeout=0.0, poll=0) is False


def test_free_port_never_signals_the_current_process(monkeypatch) -> None:
    """Regression: free_port must refuse to signal our own PID — SIGTERM to self would kill
    the TUI mid-session, leaving the terminal in raw/mouse-tracking mode (a white screen with
    SGR mouse escape codes printing on every mouse move)."""
    import os

    killed: list = []
    monkeypatch.setattr(vv._server.os, "kill", lambda pid, sig: killed.append((pid, sig)))
    monkeypatch.setattr(vv._server, "_port_is_free", lambda host, port: False)
    result = vv.free_port(os.getpid(), host="127.0.0.1", port=8765)
    assert killed == []  # os.kill was never called on ourselves
    assert result is False  # the port is (still) ours — but we did not self-destruct


def test_free_port_reports_port_state_when_kill_fails(monkeypatch) -> None:
    """A missing process (ProcessLookupError) is not an error — report the port state."""

    def _gone(pid, sig):
        raise ProcessLookupError

    monkeypatch.setattr(vv._server.os, "kill", _gone)
    monkeypatch.setattr(vv._server, "_port_is_free", lambda host, port: True)
    assert vv.free_port(999999, host="127.0.0.1", port=8765) is True
