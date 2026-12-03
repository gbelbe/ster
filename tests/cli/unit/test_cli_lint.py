"""``ster lint``: the editor's lint from the command line, with the exit codes CI relies on."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from ster.cli import app
from ster.cli._exit import ExitCode
from ster.cli._lint_cmd import files_to_lint
from ster.plugins.turtle_lsp import commit_check

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it


class _Found:
    def __init__(self, blocking: bool) -> None:
        self.blocking, self.shown = blocking, 0

    def blocks(self) -> bool:
        return self.blocking

    def show(self) -> None:
        self.shown += 1


def _check(monkeypatch: pytest.MonkeyPatch, found: _Found | None) -> list:
    asked: list = []

    def run(self, files):  # type: ignore[no-untyped-def]
        asked.append((self._fail_on, files))
        return found

    monkeypatch.setattr(commit_check.TurtleLspCommitCheck, "run", run)
    return asked


def _file(tmp_path: Path, name: str = "a.ttl") -> Path:
    path = tmp_path / name
    path.write_text("@prefix ex: <http://e/> .\nex:A a ex:T .\n", encoding="utf-8")
    return path


def test_a_file_stands_for_itself_and_a_folder_for_the_rdf_files_under_it(tmp_path: Path) -> None:
    one, two = _file(tmp_path, "b.ttl"), _file(tmp_path, "a.ttl")
    (tmp_path / "notes.txt").write_text("x")
    (tmp_path / "r.shapes.ttl").write_text("x")
    sub = tmp_path / "sub"
    sub.mkdir()
    three = _file(sub, "c.ttl")
    assert files_to_lint([tmp_path]) == sorted([one, two, three])
    assert files_to_lint([one, one]) == [one]  # each file once
    assert files_to_lint([tmp_path / "notes.txt", tmp_path / "missing.ttl"]) == []


def test_clean_files_exit_zero_and_are_shown(tmp_path: Path, monkeypatch) -> None:
    found = _Found(blocking=False)
    asked = _check(monkeypatch, found)
    file = _file(tmp_path)
    result = CliRunner().invoke(app, ["lint", str(file)])
    assert result.exit_code == ExitCode.OK
    assert asked == [(None, [file])]
    assert found.shown == 1


def test_a_blocking_finding_exits_with_problems(tmp_path: Path, monkeypatch) -> None:
    _check(monkeypatch, _Found(blocking=True))
    result = CliRunner().invoke(app, ["lint", str(_file(tmp_path)), "--fail-on", "warning"])
    assert result.exit_code == ExitCode.PROBLEMS


def test_fail_on_goes_to_the_check(tmp_path: Path, monkeypatch) -> None:
    asked = _check(monkeypatch, _Found(blocking=False))
    CliRunner().invoke(app, ["lint", str(_file(tmp_path)), "--fail-on", "info"])
    assert asked[0][0] == "info"


def test_an_unknown_severity_is_a_usage_error(tmp_path: Path, monkeypatch) -> None:
    asked = _check(monkeypatch, _Found(blocking=False))
    result = CliRunner().invoke(app, ["lint", str(_file(tmp_path)), "--fail-on", "fatal"])
    assert result.exit_code == ExitCode.USAGE
    assert asked == []


def test_nothing_to_check_is_a_usage_error(tmp_path: Path, monkeypatch) -> None:
    asked = _check(monkeypatch, _Found(blocking=False))
    result = CliRunner().invoke(app, ["lint", str(tmp_path)])
    assert result.exit_code == ExitCode.USAGE
    assert "No RDF file" in result.output
    assert asked == []


def test_a_missing_program_is_an_unexpected_failure_that_says_so(
    tmp_path: Path, monkeypatch
) -> None:
    _check(monkeypatch, None)
    result = CliRunner().invoke(app, ["lint", str(_file(tmp_path))])
    assert result.exit_code == ExitCode.UNEXPECTED
    assert "turtle-lsp" in result.output
