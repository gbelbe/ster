"""The check the commit flow runs before it commits, as the git manager describes it.

The git manager needs very little from a check: run it on some files, ask whether what it found
blocks the commit, and show what it found. It names no particular check; the composition root hands
it one (today the semanticlint plugin's, see ``ster.plugins.semanticlint.commit_check``), or none.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol


class CheckResult(Protocol):
    """What a check found in some files."""

    def blocks(self) -> bool:
        """True when what was found should stop the commit unless the user insists."""

    def show(self) -> None:
        """Print what was found."""


class CommitCheck(Protocol):
    """A check the commit flow runs on the files about to be committed."""

    def run(self, files: list[Path]) -> CheckResult | None:
        """The result, or None when the check is switched off."""
