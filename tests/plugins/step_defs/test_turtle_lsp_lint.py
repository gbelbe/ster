"""BDD step definitions for tests/features/lint/turtle_lsp_lint.feature."""

from __future__ import annotations

import json
import stat
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster.plugins.turtle_lsp import binary, runner

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it

scenarios("../../features/lint/turtle_lsp_lint.feature")

_PUMP_LINE = 3
_FILE = """@prefix ex: <http://example.org/> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
ex:Pump a ex:Thing ;
    rdfs:label "Pump" .
"""


@pytest.fixture
def ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """A folder with the file to lint and a folder that stands for PATH."""
    (tmp_path / "bin").mkdir()
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    monkeypatch.delenv(binary.ENV, raising=False)
    monkeypatch.setattr(
        binary, "BUNDLED_DIR", tmp_path / "no-wheel"
    )  # only the fake on PATH may answer
    file = tmp_path / "onto.ttl"
    file.write_text(_FILE)
    return {"dir": tmp_path, "file": file, "findings": [], "exit": 0, "stderr": "", "error": None}


def _install_fake(ctx: dict[str, Any]) -> None:
    report = {
        "files": [{"path": "onto.ttl", "diagnostics": ctx["findings"]}],
        "summary": {},
        "version": 1,
    }
    payload = ctx["dir"] / "report.json"
    payload.write_text(json.dumps(report))
    program = ctx["dir"] / "bin" / "turtle-lsp"
    program.write_text(
        f"#!/bin/sh\n/bin/cat '{payload}'\necho '{ctx['stderr']}' >&2\nexit {ctx['exit']}\n"
    )
    program.chmod(program.stat().st_mode | stat.S_IXUSR)


@given(parsers.parse('a Turtle file where the entity "{name}" is described from line {line:d}'))  # noqa: V103  # pytest-bdd step, collected by decorator
def file_with_entity(ctx: dict[str, Any], name: str, line: int) -> None:
    assert (name, line) == ("ex:Pump", _PUMP_LINE)  # the file is fixed


def _reports(ctx: dict[str, Any], severity: str, code: str, line: int) -> None:
    start = {"line": line, "column": 1}
    ctx["findings"].append(
        {
            "code": code,
            "message": f"{code} message",
            "severity": severity,
            "range": {"start": start, "end": start},
        }
    )
    _install_fake(ctx)


@given(parsers.parse('turtle-lsp reports a warning "{code}" at line {line:d} of that file'))  # noqa: V103  # pytest-bdd step, collected by decorator
def reports_warning(ctx: dict[str, Any], code: str, line: int) -> None:
    _reports(ctx, "warning", code, line)


@given(parsers.parse('turtle-lsp reports a hint "{code}" at line {line:d} of that file'))  # noqa: V103  # pytest-bdd step, collected by decorator
def reports_hint(ctx: dict[str, Any], code: str, line: int) -> None:
    _reports(ctx, "hint", code, line)


@given(parsers.parse('turtle-lsp reports an error "{code}" at line {line:d} of that file'))  # noqa: V103  # pytest-bdd step, collected by decorator
def reports_error(ctx: dict[str, Any], code: str, line: int) -> None:
    _reports(ctx, "error", code, line)


@given("turtle-lsp is not installed")  # noqa: V103  # pytest-bdd step, collected by decorator
def not_installed() -> None:
    """PATH holds an empty folder."""


@given(parsers.parse("turtle-lsp exits with {code:d} and a message"))  # noqa: V103  # pytest-bdd step, collected by decorator
def exits_badly(ctx: dict[str, Any], code: int) -> None:
    ctx["exit"], ctx["stderr"] = code, "cannot read the settings"
    _install_fake(ctx)


@when("ster lints the file")  # noqa: V103  # pytest-bdd step, collected by decorator
def lint(ctx: dict[str, Any]) -> None:
    try:
        ctx["counts"], ctx["issues"] = runner.lint_overview(ctx["file"], ctx["dir"])
    except runner.TurtleLspError as error:
        ctx["error"] = str(error)


@then(parsers.parse('the lint shows a warning "{code}" for "{subject}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def shows_warning(ctx: dict[str, Any], code: str, subject: str) -> None:
    assert ctx["issues"] == [
        {"severity": "warning", "check_id": code, "message": f"{code} message", "subject": subject}
    ]


@then(parsers.parse('the lint shows an error "{code}" for "{subject}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def shows_error(ctx: dict[str, Any], code: str, subject: str) -> None:
    assert ctx["issues"] == [
        {"severity": "error", "check_id": code, "message": f"{code} message", "subject": subject}
    ]


@then(parsers.parse('the lint shows an information "{code}" for no entity'))  # noqa: V103  # pytest-bdd step, collected by decorator
def shows_information(ctx: dict[str, Any], code: str) -> None:
    assert ctx["issues"] == [
        {"severity": "info", "check_id": code, "message": f"{code} message", "subject": ""}
    ]


@then("the lint counts 1 warning and no error")  # noqa: V103  # pytest-bdd step, collected by decorator
def counts_warning(ctx: dict[str, Any]) -> None:
    assert ctx["counts"] == {"error": 0, "warning": 1, "info": 0}


@then("the lint counts 1 information")  # noqa: V103  # pytest-bdd step, collected by decorator
def counts_information(ctx: dict[str, Any]) -> None:
    assert ctx["counts"] == {"error": 0, "warning": 0, "info": 1}


@then("ster says turtle-lsp was not found and where to get it")  # noqa: V103  # pytest-bdd step, collected by decorator
def says_not_found(ctx: dict[str, Any]) -> None:
    assert ctx["error"] == binary.NOT_FOUND
    assert "github.com/abhishekkundu25/turtle-lsp" in ctx["error"]


@then("ster says turtle-lsp failed with that message")  # noqa: V103  # pytest-bdd step, collected by decorator
def says_failed(ctx: dict[str, Any]) -> None:
    assert ctx["error"] == "turtle-lsp failed (2): cannot read the settings"
