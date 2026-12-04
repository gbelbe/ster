"""The TUI asks a port for the lint; without one nothing is active and the rest is refused by name."""

from __future__ import annotations

from pathlib import Path

import pytest

from ster.tui import lint


class _Active:
    def is_active(self) -> bool:
        return True

    def enforce_active(self) -> bool:
        return True

    def server_program(self) -> Path:
        return Path("/opt/ster/turtle-lsp")


def test_without_a_lint_nothing_is_active(monkeypatch) -> None:
    monkeypatch.setattr(lint, "_installed", None)

    assert lint.current().is_active() is False
    assert lint.current().enforce_active() is False
    assert lint.current().server_program() is None


def test_without_a_lint_nothing_is_found_and_no_feature_is_on(monkeypatch) -> None:
    monkeypatch.setattr(lint, "_installed", None)
    none = lint.current()

    assert none.config.load_config() == {}
    assert none.config.feature_enabled("icons") is False
    assert none.report.issues_by_subject([{"subject": "a"}]) == {}
    assert none.report.worst_by_subject([{"subject": "a"}]) == {}
    assert none.report.issue_summary([{"subject": "a"}]) is None
    assert none.fixes.blocking_errors([{"severity": "error"}]) == []
    assert none.fixes.fix_for({}, None) is None
    assert none.fixes.commands_for({}, None, Path("a.ttl")) == []
    assert none.overview(Path("a.ttl")) == ({}, [])


@pytest.mark.parametrize("what", ["shapes", "shacl_rules"])
def test_without_a_lint_authoring_a_rule_is_refused_by_name(monkeypatch, what: str) -> None:
    monkeypatch.setattr(lint, "_installed", None)

    with pytest.raises(LookupError, match=lint.NOT_INSTALLED):
        getattr(lint.current(), what)


def test_without_a_lint_the_config_cannot_be_written_onto_ci(monkeypatch) -> None:
    monkeypatch.setattr(lint, "_installed", None)

    with pytest.raises(LookupError, match=lint.NOT_INSTALLED):
        lint.current().config.write_onto_ci(Path("."))


def test_an_installed_lint_is_the_one_used(monkeypatch) -> None:
    monkeypatch.setattr(lint, "_installed", None)  # put back after the test
    installed = _Active()
    lint.install(installed)

    assert lint.current() is installed
    assert lint.current().is_active() is True


def test_installing_none_goes_back_to_no_lint(monkeypatch) -> None:
    monkeypatch.setattr(lint, "_installed", _Active())
    lint.install(None)

    assert lint.current().is_active() is False
