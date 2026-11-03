"""What a test that drives the CLI or the TUI sees of the terminal: plain help text, and a terminal that is present."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)  # noqa: V103  # pytest runs autouse fixtures by itself
def _plain_help_output(monkeypatch):
    """Keep typer's `--help` text free of ANSI escapes on CI as well as locally.

    typer forces Rich into terminal mode when `GITHUB_ACTIONS` (or
    `FORCE_COLOR` / `PY_COLORS`) is set, read once at import into
    `FORCE_TERMINAL`. On GitHub every help assertion then searched text laced
    with escape codes and failed, while passing locally. Patched per test
    because the value is read when help is rendered, not when typer is imported.
    See tests/cli/unit/test_help_output_is_plain.py.
    """
    monkeypatch.setattr("typer.rich_utils.FORCE_TERMINAL", False)


@pytest.fixture(autouse=True)  # noqa: V103  # pytest runs autouse fixtures by itself
def _a_terminal_is_present(monkeypatch):
    """Tests drive prompts by patching Rich, as if someone were typing.

    Under pytest stdin is never a terminal, so ster.ask would refuse every
    question. Tests of the no-terminal path switch this back off themselves.
    """
    monkeypatch.setattr("ster.ask.has_terminal", lambda: True)
