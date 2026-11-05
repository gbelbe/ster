"""The semanticlint plugin, as the TUI's lint port: its own modules behind the facets, the cached lint behind overview."""

from __future__ import annotations

from pathlib import Path

from ster.plugins.semanticlint import config, fixes, lint_cache, report, runner, shapes_author
from ster.plugins.semanticlint.service import SemanticLint

SUMMARY = ({"error": 1}, [{"severity": "error", "subject": "ex:a"}])


def test_the_facets_are_the_plugins_modules() -> None:
    lint = SemanticLint()

    assert lint.config is config
    assert lint.report is report
    assert lint.fixes is fixes
    assert lint.shapes is shapes_author


def test_it_is_active_when_the_plugin_is(monkeypatch) -> None:
    monkeypatch.setattr("ster.plugins.semanticlint.is_active", lambda: True)

    assert SemanticLint().is_active() is True


def test_it_is_not_active_when_the_plugin_is_not(monkeypatch) -> None:
    monkeypatch.setattr("ster.plugins.semanticlint.is_active", lambda: False)

    assert SemanticLint().is_active() is False


def test_it_enforces_when_the_plugin_does(monkeypatch) -> None:
    monkeypatch.setattr("ster.plugins.semanticlint.enforce_active", lambda: True)

    assert SemanticLint().enforce_active() is True


def test_the_overview_is_computed_through_the_cache_keyed_by_the_config(monkeypatch) -> None:
    calls: list = []
    monkeypatch.setattr(config, "load_config", lambda: {"k": 1})
    monkeypatch.setattr(lint_cache, "config_hash", lambda cfg: f"hash-of-{cfg['k']}")
    monkeypatch.setattr(
        runner, "lint_overview", lambda path: calls.append(("lint", path)) or SUMMARY
    )

    def through_the_cache(path, key, compute):
        calls.append(("cache", path, key))
        return compute()

    monkeypatch.setattr(lint_cache, "get_or_compute", through_the_cache)

    assert SemanticLint().overview(Path("a.ttl")) == SUMMARY
    assert calls == [("cache", Path("a.ttl"), "hash-of-1"), ("lint", Path("a.ttl"))]
