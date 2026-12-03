"""The lint as the git manager's pre-commit check.

``ster.git.manager.CommitCheck`` is what the commit flow asks of a check; this adapter answers it with the same
lint the TUI shows (turtle-lsp, plus ster's own findings), so the commit gate matches what the person saw while
editing. It blocks from the severity ``fail_on`` of the global ``quality.json``. The composition root hands it to
the manager; it does not import the git manager, a structural match is all the port needs.
"""

from __future__ import annotations

from pathlib import Path

from rich.markup import escape

from ster.plugins.semanticlint import config
from ster.plugins.semanticlint.project_shapes import project_root_of

from . import binary, service
from .report import ERROR, INFO, WARNING

_ORDER = {INFO: 0, WARNING: 1, ERROR: 2}
_STYLE = {ERROR: "bold red", WARNING: "yellow", INFO: "blue"}
_SEVERITY = "severity"

Issue = dict[str, str]


def blocks(issues: list[Issue], fail_on: str) -> bool:
    """True when an issue is at *fail_on* or worse (an unknown *fail_on* is ``error``)."""
    threshold = _ORDER.get(fail_on, _ORDER[ERROR])
    return any(_ORDER[issue[_SEVERITY]] >= threshold for issue in issues)


def _line(issue: Issue) -> str:
    style = _STYLE[issue[_SEVERITY]]
    subject = issue["subject"].split("/")[-1].split("#")[-1]
    where = f" {subject}" if subject else ""
    code = escape(f"[{issue['check_id']}]")
    return f"  [{style}]{issue['severity'].upper():7}[/{style}] {code}{escape(where)}: {escape(issue['message'])}"


class _Found:
    """What the lint found in the files, and the severity from which it blocks a commit."""

    def __init__(self, issues: list[Issue], fail_on: str) -> None:
        self._issues = issues
        self._fail_on = fail_on

    def blocks(self) -> bool:
        return blocks(self._issues, self._fail_on)

    def show(self) -> None:
        from rich.console import Console
        from rich.rule import Rule

        out = Console()
        out.print()
        out.print(Rule("[bold]lint[/bold]", style="dim"))
        if not self._issues:
            out.print("  [green]✓[/green] No issues found.")
        for issue in self._issues:
            out.print(_line(issue))
        if self._issues:
            out.print(f"\n  {len(self._issues)} finding(s)  [dim](fail-on: {self._fail_on})[/dim]")
        out.print()


class TurtleLspCommitCheck:
    """Run the lint on the files about to be committed (or, with *fail_on*, on any files: ``ster lint``)."""

    def __init__(self, fail_on: str | None = None, settings: dict | None = None) -> None:
        self._fail_on = fail_on
        self._settings = settings

    def run(self, files: list[Path]) -> _Found | None:
        """None when turtle-lsp is not there (the gate is skipped)."""
        if binary.find() is None:
            return None
        issues: list[Issue] = []
        for file in files:
            issues.extend(service.lint_issues(file, project_root_of(file), self._settings))
        return _Found(
            issues, self._fail_on or str((self._settings or config.load_config())["fail_on"])
        )
