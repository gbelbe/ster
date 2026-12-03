"""A plugin that is on but whose package is missing says so, with the command that works where ster runs."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from ster import plugins
from ster.cli import _constants, _history, _query_launcher, _workspace_ui
from ster.plugins import semanticdiff
from ster.tui.config_modal._plugins_mixin import _PluginsMixin

DIFF, LINT = "semanticdiff", "fakelib"


@pytest.fixture
def fake_plugin(monkeypatch):
    """A plugin that needs a package (``fakelib``) and whose ``deps.is_installed`` the test sets."""
    from ster.plugins import registry

    spec = registry.PluginSpec(
        id=LINT,
        name="Fake Lib",
        description="A plugin that needs a package.",
        dependency="fakelib>=1",
        module="fakelib",
        extra="fakelib",
    )
    monkeypatch.setattr(registry, "_PLUGINS", (*registry._PLUGINS, spec))

    def installed(value: bool) -> None:
        deps = SimpleNamespace(is_installed=lambda: value)
        monkeypatch.setitem(sys.modules, f"ster.plugins.{LINT}.deps", deps)

    return installed


# ── whether it is missing ─────────────────────────────────────────────────────


def test_a_plugin_whose_package_is_missing_says_what_and_how(monkeypatch, tmp_path, fake_plugin):
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    fake_plugin(False)
    message = plugins.missing_dependency(LINT)
    assert message is not None
    assert "Fake Lib" in message
    assert "fakelib package" in message
    assert message.endswith("Run: pip install 'ster[fakelib]'")


def test_a_plugin_whose_package_is_there_has_nothing_missing(fake_plugin):
    fake_plugin(True)
    assert plugins.missing_dependency(LINT) is None


def test_a_plugin_with_no_package_and_an_unknown_one_have_nothing_missing():
    assert plugins.missing_dependency("mcp") is None
    assert plugins.missing_dependency("nope") is None


# ── where it is said ──────────────────────────────────────────────────────────


def test_the_plugins_tab_puts_the_problem_under_the_card(monkeypatch, tmp_path, fake_plugin):
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    fake_plugin(False)
    [line] = _PluginsMixin._plugin_problem(None, LINT)  # type: ignore[arg-type]
    assert "pip install 'ster[fakelib]'" in str(line.render())  # the brackets are text, not markup


def test_the_plugins_tab_adds_nothing_when_nothing_is_missing(fake_plugin):
    fake_plugin(True)
    assert _PluginsMixin._plugin_problem(None, LINT) == []  # type: ignore[arg-type]


def _toggle(plugin_id: str, value: bool):
    notes: list[tuple] = []
    modal = SimpleNamespace(notify=lambda message, **kw: notes.append((message, kw)))
    event = SimpleNamespace(value=value, checkbox=SimpleNamespace(id=f"cfg-plugin-{plugin_id}"))
    _PluginsMixin._warn_when_plugin_cannot_run(modal, event)  # type: ignore[arg-type]
    return notes


def test_switching_on_a_plugin_that_cannot_run_warns(monkeypatch, tmp_path, fake_plugin):
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    fake_plugin(False)
    [(message, kw)] = _toggle(LINT, True)
    assert "pip install 'ster[fakelib]'" in message
    assert kw["severity"] == "warning"


def test_switching_a_plugin_off_or_one_that_can_run_says_nothing(fake_plugin):
    fake_plugin(False)
    assert _toggle(LINT, False) == []
    fake_plugin(True)
    assert _toggle(LINT, True) == []
    assert _toggle("mcp", True) == []


def test_the_home_menu_keeps_a_row_for_a_plugin_that_is_on_but_not_installed(monkeypatch):
    monkeypatch.setattr(semanticdiff, "is_active", lambda: False)
    monkeypatch.setattr(plugins, "is_enabled", lambda plugin_id: plugin_id == DIFF)
    rows = dict(_workspace_ui._home_actions())
    assert "not installed" in rows[_constants._HISTORY_SENTINEL]


def test_the_home_menu_has_no_row_for_a_plugin_that_is_off(monkeypatch):
    monkeypatch.setattr(semanticdiff, "is_active", lambda: False)
    monkeypatch.setattr(plugins, "is_enabled", lambda _plugin_id: False)
    assert _constants._HISTORY_SENTINEL not in dict(_workspace_ui._home_actions())


def test_choosing_that_row_prints_the_fix_instead_of_opening_nothing(monkeypatch):
    said: list[str] = []
    monkeypatch.setattr(semanticdiff, "is_active", lambda: False)
    monkeypatch.setattr(plugins, "is_enabled", lambda plugin_id: plugin_id == DIFF)
    monkeypatch.setattr(plugins, "missing_dependency", lambda _id: "needs the thing. Run: do it")
    monkeypatch.setattr(_history.console, "print", lambda text: said.append(text))
    assert (
        _query_launcher._dispatch_menu_action(_constants._HISTORY_SENTINEL, [Path("a.ttl")]) is True
    )
    assert "Run: do it" in said[0]


def _order(monkeypatch, agent_ready: bool) -> list[object]:
    from ster.plugins import talk_to_graph

    monkeypatch.setattr(semanticdiff, "is_active", lambda: True)
    monkeypatch.setattr(talk_to_graph, "agent_ready", lambda: agent_ready)
    return [sentinel for sentinel, _label in _workspace_ui._home_actions()]


def test_the_history_row_sits_just_above_the_mcp_row(monkeypatch):
    order = _order(monkeypatch, agent_ready=False)
    assert order.index(_constants._HISTORY_SENTINEL) == order.index(_constants._MCP_SENTINEL) - 1


def test_the_history_row_sits_just_above_the_agent_row_when_that_replaces_mcp(monkeypatch):
    order = _order(monkeypatch, agent_ready=True)
    assert order.index(_constants._HISTORY_SENTINEL) == order.index(_constants._AGENT_SENTINEL) - 1
