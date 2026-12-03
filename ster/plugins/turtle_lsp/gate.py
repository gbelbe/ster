"""The lint behind the command line's :class:`~ster.core.ports.LintGate` port."""

from __future__ import annotations

from pathlib import Path

from ster.plugins.semanticlint.config import load_project_config

from .commit_check import TurtleLspCommitCheck
from .service import TurtleLint


class TurtleLspGate:
    """turtle-lsp, as the commands ask for it."""

    def commit_check(
        self, fail_on: str | None = None, project: Path | None = None
    ) -> TurtleLspCommitCheck:
        settings = load_project_config(project) if project is not None else None
        return TurtleLspCommitCheck(fail_on, settings)

    def prewarm(self, path: Path) -> None:
        """Have the lint of *path* cached; a failure is swallowed, so opening the file never waits on it."""
        try:
            lint = TurtleLint()
            if lint.is_active():
                lint.overview(path)
        except Exception:  # noqa: BLE001  # pre-warming must never block opening the file
            return
