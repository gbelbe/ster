"""The semanticlint plugin as the git manager's pre-commit check.

``ster.git.manager.CommitCheck`` is what the commit flow asks of a check; this adapter answers it
with the plugin's runner and its global ``quality.json``, the same config the TUI live view uses, so
the commit gate matches what you saw while editing. The composition root hands it to the manager.
It does not import the git manager: a structural match is all the port needs.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # types only: semanticlint is an optional plugin dependency
    from semanticlint.checks.base import Severity, Violation


class _Found:
    """What the plugin found in the files, and the severity from which it blocks a commit."""

    def __init__(self, violations: list[Violation], fail_on: Severity) -> None:
        self._violations = violations
        self._fail_on = fail_on

    def blocks(self) -> bool:
        from .runner import has_blocking_violations

        return has_blocking_violations(self._violations, self._fail_on)

    def show(self) -> None:
        from .runner import display_violations

        display_violations(self._violations, self._fail_on)


class SemanticlintCommitCheck:
    """Run semanticlint on the files about to be committed, when the plugin is active."""

    def run(self, files: list[Path]) -> _Found | None:
        """None when the plugin is disabled or not installed (the gate is skipped)."""
        from ster.plugins import semanticlint

        from . import config
        from .runner import lint_files

        if not semanticlint.is_active():
            return None
        return _Found(lint_files(files, config.build_check_config()), config.fail_on_severity())
