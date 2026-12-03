"""Run ``turtle-lsp check`` on a file and read what it reports."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from ster.source_lines import SourceLines

from . import binary, report

# turtle-lsp exits 0 with nothing to report, 1 with findings, 2 when it could not do the check.
_FINDINGS = {0, 1}
_TIMEOUT_S = 120


class TurtleLspError(RuntimeError):
    """turtle-lsp is missing, or could not check the file."""


def check(path: Path, root: Path | None = None) -> dict:
    """The JSON report of ``turtle-lsp check`` on *path*, with *root* as the workspace (default: the file's folder)."""
    program = binary.find()
    if program is None:
        raise TurtleLspError(binary.NOT_FOUND)
    workspace = root if root is not None else path.parent
    command = [str(program), "check", "--format", "json", "--root", str(workspace), str(path)]
    try:
        done = subprocess.run(  # noqa: S603  # the program is the one found by binary.find(), the arguments are paths
            command, capture_output=True, text=True, timeout=_TIMEOUT_S, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise TurtleLspError(f"turtle-lsp could not run: {error}") from error
    if done.returncode not in _FINDINGS:
        raise TurtleLspError(f"turtle-lsp failed ({done.returncode}): {done.stderr.strip()}")
    try:
        return json.loads(done.stdout)
    except json.JSONDecodeError as error:
        raise TurtleLspError(f"turtle-lsp printed no JSON report: {error}") from error


def lint_overview(
    path: Path, root: Path | None = None
) -> tuple[dict[str, int], list[dict[str, str]]]:
    """``(counts, issues)`` of *path*: the plain data the TUI shows."""
    parsed = check(path, root)
    issues = report.issues_of(parsed, _lines_of(path, root))
    return report.counts_of(issues), issues


def _lines_of(path: Path, root: Path | None):  # type: ignore[no-untyped-def]
    """A lookup of the statement lines of the file a report names (its path is relative to the workspace)."""
    base = root if root is not None else path.parent

    def lookup(name: str) -> SourceLines | None:
        candidate = Path(name)
        return SourceLines.from_file(candidate if candidate.is_absolute() else base / candidate)

    return lookup
