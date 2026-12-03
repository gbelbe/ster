"""The report of turtle-lsp as ster's issue dicts: severities, subjects and counts."""

from __future__ import annotations

from pathlib import Path

import pytest

from ster.plugins.turtle_lsp import binary, report
from ster.source_lines import SourceLines

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it


def _finding(severity: str, code: str = "x", line: int | None = 1) -> dict:
    found: dict = {"code": code, "message": "m", "severity": severity}
    if line is not None:
        found["range"] = {"start": {"line": line, "column": 1}}
    return found


def _report(*findings: dict, path: str = "a.ttl") -> dict:
    return {"files": [{"path": path, "diagnostics": list(findings)}]}


@pytest.mark.parametrize(
    ("turtle_lsp", "ster"),
    [
        ("error", "error"),
        ("warning", "warning"),
        ("info", "info"),
        ("hint", "info"),
        ("odd", "info"),
    ],
)
def test_each_severity_of_turtle_lsp_maps_to_one_ster_shows(turtle_lsp: str, ster: str) -> None:
    [issue] = report.issues_of(_report(_finding(turtle_lsp)), lambda _name: None)
    assert issue["severity"] == ster


def test_an_issue_carries_the_code_and_the_message() -> None:
    [issue] = report.issues_of(_report(_finding("error", code="syntax")), lambda _name: None)
    assert issue == {"severity": "error", "check_id": "syntax", "message": "m", "subject": ""}


def test_one_finding_marked_on_two_statements_of_a_subject_is_listed_once_regression(
    tmp_path: Path,
) -> None:
    # Root cause: turtle-lsp marks each offending label of an entity, so "2 prefLabels" came as two findings and
    # the TUI counted two errors where semanticlint counted one.
    lines = _lines(tmp_path)
    issues = report.issues_of(
        _report(
            _finding("warning", code="multiple-labels", line=2),
            _finding("warning", code="multiple-labels", line=3),
        ),
        lambda _name: lines,
    )
    assert len(issues) == 1
    assert issues[0]["subject"] == "http://e/A"


def test_findings_that_differ_in_code_or_subject_are_all_listed(tmp_path: Path) -> None:
    lines = _lines(tmp_path)
    issues = report.issues_of(
        _report(
            _finding("warning", code="a", line=2),
            _finding("warning", code="b", line=2),
            _finding("warning", code="a", line=4),
        ),
        lambda _name: lines,
    )
    assert [(i["check_id"], i["subject"]) for i in issues] == [
        ("a", "http://e/A"),
        ("b", "http://e/A"),
        ("a", "http://e/B"),
    ]


def _lines(tmp_path: Path) -> SourceLines:
    file = tmp_path / "a.ttl"
    file.write_text("@prefix ex: <http://e/> .\nex:A a ex:T ;\n  ex:p 1 .\nex:B a ex:T .\n")
    lines = SourceLines.from_file(file)
    assert lines is not None
    return lines


@pytest.mark.parametrize(
    ("line", "subject"),
    [(0, ""), (1, ""), (2, "http://e/A"), (3, "http://e/A"), (4, "http://e/B"), (9, "http://e/B")],
)
def test_a_finding_is_filed_under_the_statement_it_is_in(
    tmp_path: Path, line: int, subject: str
) -> None:
    # turtle-lsp and ster both count lines from 1 (line 0 is before the first statement).
    lines = _lines(tmp_path)
    [issue] = report.issues_of(_report(_finding("warning", line=line)), lambda _name: lines)
    assert issue["subject"] == subject


def test_a_finding_with_no_range_has_no_subject(tmp_path: Path) -> None:
    lines = _lines(tmp_path)
    [issue] = report.issues_of(_report(_finding("warning", line=None)), lambda _name: lines)
    assert issue["subject"] == ""


def test_the_file_name_goes_to_the_lookup() -> None:
    asked: list[str] = []
    report.issues_of(_report(_finding("hint"), path="sub/b.ttl"), lambda name: asked.append(name))
    assert asked == ["sub/b.ttl"]


def test_an_empty_report_has_no_issues() -> None:
    assert report.issues_of({"files": []}, lambda _name: None) == []
    assert report.issues_of({}, lambda _name: None) == []


def test_counts_by_severity() -> None:
    issues = [{"severity": s} for s in ("error", "error", "warning", "info", "info", "info")]
    assert report.counts_of(issues) == {"error": 2, "warning": 1, "info": 3}  # type: ignore[arg-type]
    assert report.counts_of([]) == {"error": 0, "warning": 0, "info": 0}


def test_the_program_is_the_named_one_else_the_one_on_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    named = tmp_path / "named"
    named.write_text("#!/bin/sh\n")
    named.chmod(0o755)
    on_path = tmp_path / "bin"
    on_path.mkdir()
    (on_path / "turtle-lsp").write_text("#!/bin/sh\n")
    (on_path / "turtle-lsp").chmod(0o755)
    monkeypatch.setattr(binary, "BUNDLED_DIR", tmp_path / "no-wheel")
    monkeypatch.setenv("PATH", str(on_path))
    monkeypatch.delenv(binary.ENV, raising=False)
    assert binary.find() == on_path / "turtle-lsp"
    monkeypatch.setenv(binary.ENV, str(named))
    assert binary.find() == named
    named.chmod(0o644)  # named but not runnable: fall back to PATH
    assert binary.find() == on_path / "turtle-lsp"
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    assert binary.find() is None


def test_the_program_in_the_wheel_comes_after_the_named_one_and_before_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bundled_dir = tmp_path / "_bin"
    bundled_dir.mkdir()
    bundled = bundled_dir / "turtle-lsp"
    bundled.write_text("#!/bin/sh\n")
    bundled.chmod(0o755)
    on_path = tmp_path / "bin"
    on_path.mkdir()
    (on_path / "turtle-lsp").write_text("#!/bin/sh\n")
    (on_path / "turtle-lsp").chmod(0o755)
    named = tmp_path / "named"
    named.write_text("#!/bin/sh\n")
    named.chmod(0o755)
    monkeypatch.setattr(binary, "BUNDLED_DIR", bundled_dir)
    monkeypatch.setattr(binary.sys, "platform", "linux")
    monkeypatch.setenv("PATH", str(on_path))
    monkeypatch.delenv(binary.ENV, raising=False)
    assert binary.find() == bundled
    monkeypatch.setenv(binary.ENV, str(named))
    assert binary.find() == named
    monkeypatch.delenv(binary.ENV)
    bundled.chmod(0o644)  # not runnable: PATH is next
    assert binary.find() == on_path / "turtle-lsp"


def test_on_windows_the_program_in_the_wheel_is_the_exe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "turtle-lsp.exe").write_text("x")
    (tmp_path / "turtle-lsp.exe").chmod(0o755)
    monkeypatch.setattr(binary, "BUNDLED_DIR", tmp_path)
    monkeypatch.setattr(binary.sys, "platform", "win32")
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    monkeypatch.delenv(binary.ENV, raising=False)
    assert binary.find() == tmp_path / "turtle-lsp.exe"


@pytest.mark.parametrize("code", sorted(report.BLOCKING))
@pytest.mark.parametrize("severity", ["warning", "info", "hint"])
def test_a_modelling_mistake_is_an_error_whatever_turtle_lsp_calls_it(
    code: str, severity: str
) -> None:
    [issue] = report.issues_of(_report(_finding(severity, code=code)), lambda _name: None)
    assert issue["severity"] == "error"


def test_another_code_keeps_its_severity() -> None:
    [issue] = report.issues_of(
        _report(_finding("warning", code="unused-prefix")), lambda _name: None
    )
    assert issue["severity"] == "warning"


def _issue(code: str) -> dict[str, str]:
    return {"severity": "warning", "check_id": code, "message": "m", "subject": ""}


@pytest.mark.parametrize(
    ("select", "ignore", "kept"),
    [
        ([], [], ["skos-label-overlap", "multiple-labels", "syntax"]),
        ([], ["multiple-labels"], ["skos-label-overlap", "syntax"]),
        ([], ["skos"], ["multiple-labels", "syntax"]),  # a prefix up to the dash
        (
            [],
            ["sko"],
            ["skos-label-overlap", "multiple-labels", "syntax"],
        ),  # not a bare string prefix
        (["skos"], [], ["skos-label-overlap"]),
        (["skos", "syntax"], ["skos-label-overlap"], ["syntax"]),  # ignore wins over select
        (["nothing"], [], []),
    ],
)
def test_select_and_ignore_filter_by_code_or_prefix(select, ignore, kept) -> None:
    issues = [_issue(c) for c in ("skos-label-overlap", "multiple-labels", "syntax")]
    assert [i["check_id"] for i in report.filtered(issues, select, ignore)] == kept
