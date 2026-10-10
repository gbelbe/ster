"""Closing the viewer must not leave the terminal silent and stuck on a slow remote.

After the viewer closes, ster finishes the git flow: it waits for the fetch started when the
file opened, pulls, then commits and pushes. With a remote that is slow or gone that used to
mean up to 15 s of nothing, and a git call with no deadline at all could block for good.
"""

from __future__ import annotations

import io
import subprocess
import threading
import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from rich.console import Console

from ster.cli import _viewer, _workspace_ui
from ster.git.manager import _subprocess
from ster.git.manager._sync import _SyncMixin

SHORT_WAIT_S = 0.05
QUICK_S = 1.0  # what "returns promptly" means for a test that would otherwise wait on a timer


@pytest.fixture
def screen(monkeypatch):
    out = io.StringIO()
    monkeypatch.setattr(_viewer, "console", Console(file=out, width=120, force_terminal=False))
    return out


# ── a git call can be given a deadline, and failing it is an ordinary failure ──


def test_a_git_call_past_its_deadline_is_killed_and_reported_as_a_failure(monkeypatch):
    def hang(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], kwargs["timeout"])

    monkeypatch.setattr(subprocess, "run", hang)

    result = _subprocess._git("fetch", "--quiet", "origin", timeout=7)

    assert result.returncode == 124
    assert "timed out after 7s" in result.stderr
    assert "did not answer" in result.stderr


def test_the_deadline_reaches_the_subprocess(monkeypatch):
    seen = {}

    def run(*args, **kwargs):
        seen.update(kwargs)
        return subprocess.CompletedProcess(args[0], 0, "", "")

    monkeypatch.setattr(subprocess, "run", run)

    _subprocess._git("status")
    assert seen["timeout"] is None  # local commands are not given one
    _subprocess._git("fetch", timeout=3)
    assert seen["timeout"] == 3


class _Repo(_SyncMixin):
    taxonomy_path = Path("/tmp/repo/onto.ttl")

    def __init__(self):
        self._cfg = {"remote_url": "git://example/x.git", "main_branch": "main"}

    def _repo(self):
        return "/tmp/repo"


def test_every_call_that_reaches_the_remote_has_a_deadline(monkeypatch):
    calls = []

    def git(*args, cwd=None, timeout=None):
        calls.append((args[0], timeout))
        return subprocess.CompletedProcess(args, 0, "1\n", "")

    monkeypatch.setattr(_subprocess, "_git", git)
    monkeypatch.setattr("ster.ask.confirm", lambda *a, **k: True)

    _Repo().fetch_remote()
    _Repo()._offer_pull_inner("/tmp/repo", fetch_first=True)

    network = [(name, timeout) for name, timeout in calls if name in ("fetch", "pull")]
    assert {name for name, _ in network} == {"fetch", "pull"}
    assert all(timeout == _subprocess.NETWORK_TIMEOUT_S for _, timeout in network)


# ── closing the viewer: a short, visible wait, never a silent long one ─────────


def test_a_remote_that_has_not_answered_is_skipped_quickly_and_the_user_is_told(
    monkeypatch, screen
):
    monkeypatch.setattr(_viewer, "_FETCH_WAIT_S", SHORT_WAIT_S)
    gm = MagicMock()
    never = threading.Event()  # the background fetch is still stuck

    started = time.monotonic()
    _viewer._finish_configured_git(gm, never)

    assert time.monotonic() - started < QUICK_S
    assert "slow to answer" in screen.getvalue()
    gm.check_and_pull.assert_not_called()  # nothing fetched, so nothing to pull
    gm.commit_and_push.assert_called_once()  # the person's edits still go through


def test_a_finished_fetch_is_pulled_without_waiting(screen):
    gm = MagicMock()
    gm.check_and_pull.return_value = None
    done = threading.Event()
    done.set()

    _viewer._finish_configured_git(gm, done)

    gm.check_and_pull.assert_called_once()
    assert "slow to answer" not in screen.getvalue()


def test_a_fetch_that_finishes_while_waiting_is_still_pulled(monkeypatch, screen):
    monkeypatch.setattr(_viewer, "_FETCH_WAIT_S", 5)
    gm = MagicMock()
    gm.check_and_pull.return_value = None
    event = threading.Event()
    threading.Timer(0.05, event.set).start()

    started = time.monotonic()
    _viewer._finish_configured_git(gm, event)

    assert time.monotonic() - started < QUICK_S  # woke when it finished, not after 5 s
    gm.check_and_pull.assert_called_once()


def test_the_wait_is_short_enough_to_be_a_courtesy_not_a_hang():
    assert _viewer._FETCH_WAIT_S <= 5


# ── the home menu: the query screen is a keystroke in the viewer, not a row ────


def test_the_home_menu_has_no_sparql_query_row():
    labels = [label for _action, label in _workspace_ui._home_actions()]

    assert not any("SPARQL" in label for label in labels)
    assert any("Viewer" in label for label in labels)
    assert any("Quit" in label for label in labels)
