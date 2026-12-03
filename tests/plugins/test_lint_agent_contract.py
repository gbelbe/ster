"""What any Lint and Agent answers when there is nothing to lint and no agent to ask, real adapter and null object alike.

The TUI starts with the null objects and the root swaps in the real ones, so the two must agree on the empty case:
a screen must not be able to tell, from these answers, which one it was given.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ster import plugins
from ster.model import Taxonomy
from ster.plugins.talk_to_graph.service import TalkToGraph
from ster.plugins.turtle_lsp import binary
from ster.plugins.turtle_lsp.service import TurtleLint
from ster.tui.agent import NoAgent
from ster.tui.lint import NoLint

ERROR = {"severity": "error", "check_id": "c", "message": "m", "subject": "ex:a"}
INFO = {"severity": "info", "check_id": "c", "message": "m", "subject": "ex:b"}


def _switch_every_plugin_off(monkeypatch) -> None:
    """Every plugin off, as on a machine where nothing is switched on."""
    monkeypatch.setattr(plugins, "is_enabled", lambda _plugin_id: False)


@pytest.fixture(params=["turtle-lsp", "none"])
def lint(request, monkeypatch):
    _switch_every_plugin_off(monkeypatch)
    monkeypatch.setattr(binary, "find", lambda: None)  # a machine where the program is not there
    return TurtleLint() if request.param == "turtle-lsp" else NoLint()


@pytest.fixture(params=["talk_to_graph", "none"])
def agent(request, monkeypatch):
    _switch_every_plugin_off(monkeypatch)
    return TalkToGraph() if request.param == "talk_to_graph" else NoAgent()


# ── Lint ──────────────────────────────────────────────────────────────────────


def test_a_lint_that_is_off_is_not_active_and_does_not_enforce(lint) -> None:
    assert lint.is_active() is False
    assert lint.enforce_active() is False


def test_no_issue_means_no_group_no_worst_and_no_summary(lint) -> None:
    assert lint.report.issues_by_subject([]) == {}
    assert lint.report.worst_by_subject([]) == {}
    assert lint.report.issue_summary([]) is None


def test_info_alone_is_not_summarised(lint) -> None:
    assert lint.report.issue_summary([INFO]) is None


def test_nothing_blocks_a_save_when_there_is_no_issue(lint) -> None:
    assert lint.fixes.blocking_errors([]) == []


def test_a_fix_is_looked_for_only_when_there_is_something_to_fix(lint) -> None:
    assert lint.fixes.commands_for({}, Taxonomy(), Path("a.ttl")) == []


# ── Agent ─────────────────────────────────────────────────────────────────────


def test_an_agent_that_is_off_is_not_enabled(agent) -> None:
    assert agent.is_enabled() is False


def test_the_agents_set_up_are_a_list_of_label_and_recipe(agent) -> None:
    options = agent.agent_options()

    assert isinstance(options, list)
    assert all(isinstance(label, str) and isinstance(recipe, str) for label, recipe in options)


def test_the_chosen_agent_is_a_recipe_or_none(agent) -> None:
    choice = agent.agent_choice()

    assert choice is None or isinstance(choice, str)
