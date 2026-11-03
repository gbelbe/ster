"""BDD step definitions for tests/features/tui/signal_exit.feature."""

from __future__ import annotations

import signal
from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from ster.tui import _run

scenarios("../../features/tui/signal_exit.feature")


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {"calls": []}


@given("ster is ended by SIGTERM with no app loop running")  # noqa: V103
def ended_by_sigterm(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    calls = ctx["calls"]
    monkeypatch.setattr(
        _run.signal, "signal", lambda signum, handler: calls.append(("signal", signum, handler))
    )
    monkeypatch.setattr(_run.signal, "raise_signal", lambda signum: calls.append(("raise", signum)))


@when("ster dies of that signal")  # noqa: V103
def dies_of_signal(ctx: dict[str, Any]) -> None:
    _run._die_of(signal.SIGTERM)


@then("the signal's default action is restored first")  # noqa: V103
def default_action_restored_first(ctx: dict[str, Any]) -> None:
    assert ctx["calls"][0] == ("signal", signal.SIGTERM, signal.SIG_DFL)


@then("the signal is then sent to ster's own process")  # noqa: V103
def signal_sent_to_own_process(ctx: dict[str, Any]) -> None:
    assert ctx["calls"][1:] == [("raise", signal.SIGTERM)]
