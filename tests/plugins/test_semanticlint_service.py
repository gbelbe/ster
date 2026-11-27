"""The semanticlint plugin, as the TUI's lint port: its own modules behind the facets, the cached lint behind overview."""

from __future__ import annotations

import pytest

from ster.plugins.semanticlint import config, fixes, lint_cache, report, shapes_author
from ster.plugins.semanticlint.service import SemanticLint

SUMMARY = ({"error": 1}, [{"severity": "error", "subject": "ex:a"}])

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests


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


def test_the_overview_is_computed_through_the_cache_keyed_by_the_config_and_the_project_files(
    monkeypatch, tmp_path
) -> None:
    from ster.plugins.semanticlint import project_lint

    calls: list = []
    path, other = tmp_path / "a.ttl", tmp_path / "b.ttl"
    shapes = tmp_path / "r.shapes.ttl"
    monkeypatch.setattr(config, "load_config", lambda: {"k": 1})
    monkeypatch.setattr(config, "build_check_config", lambda: "the-config")
    monkeypatch.setattr(project_lint, "project_shapes_files", lambda p: [shapes])
    monkeypatch.setattr(lint_cache, "files_hash", lambda files: f"files-{[f.name for f in files]}")
    monkeypatch.setattr(lint_cache, "config_hash", lambda cfg: f"hash-of-{cfg}")
    monkeypatch.setattr(
        project_lint,
        "lint_project",
        lambda *args: calls.append(("lint", *args)) or SUMMARY,
    )

    def through_the_cache(path, key, compute):
        calls.append(("cache", path, key))
        return compute()

    monkeypatch.setattr(lint_cache, "get_or_compute", through_the_cache)

    assert SemanticLint().overview(path, (other,)) == SUMMARY
    assert calls == [
        (
            "cache",
            path,
            "hash-of-{'k': 1, 'with': \"files-['b.ttl', 'r.shapes.ttl']\"}",
        ),
        ("lint", path, (other,), [shapes], "the-config"),
    ]
