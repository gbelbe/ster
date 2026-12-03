"""The lint the commands use, behind the :class:`~ster.core.ports.LintGate` port.

The commands depend on the port only. The composition root installs the real one with :func:`install`; until then
:func:`current` answers with one that has no lint, so the commands run where there is none and say so.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..core.ports import LintGate

NOT_AVAILABLE = "The lint is not available here: turtle-lsp was not found. Reinstall ster, or set STER_TURTLE_LSP."


class NoLintGate:
    """A lint that is not there: its check finds nothing to run, and there is nothing to prepare."""

    def commit_check(self, _fail_on: str | None = None, _project: Path | None = None) -> Any:
        return self

    def run(self, _files: list[Path]) -> None:
        return None

    def prewarm(self, _path: Path) -> None:
        return None


_installed: LintGate | None = None


def install(gate: LintGate | None) -> None:
    """Make *gate* the lint the commands use; None goes back to having none."""
    global _installed  # noqa: PLW0603
    _installed = gate


def current() -> LintGate:
    """The installed lint, or one that is not there."""
    return _installed if _installed is not None else NoLintGate()
