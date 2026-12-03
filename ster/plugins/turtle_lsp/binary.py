"""Finding the ``turtle-lsp`` program: the one named by the environment, the one ster's wheel carries, else the one on ``PATH``."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

#: The environment variable that names the program to run, for a machine where it is not on ``PATH``.
ENV = "STER_TURTLE_LSP"
PROGRAM = "turtle-lsp"
#: Where a platform wheel of ster keeps the program (see ``scripts/fetch_turtle_lsp.py``).
BUNDLED_DIR = Path(__file__).resolve().parents[2] / "_bin"
NOT_FOUND = (
    "turtle-lsp was not found. ster needs it to lint .ttl files: install it from "
    "https://github.com/abhishekkundu25/turtle-lsp/releases and put it on PATH, "
    f"or set {ENV} to its full path."
)


def _program_file() -> str:
    return "turtle-lsp.exe" if sys.platform.startswith("win") else PROGRAM


def _runnable(candidate: Path) -> bool:
    return candidate.is_file() and os.access(candidate, os.X_OK)


def find() -> Path | None:
    """The program to run: ``$STER_TURTLE_LSP`` when it names an executable file, else the one in ster's wheel,
    else ``turtle-lsp`` on ``PATH``."""
    named = os.environ.get(ENV)
    if named and _runnable(Path(named)):
        return Path(named)
    bundled = BUNDLED_DIR / _program_file()
    if _runnable(bundled):
        return bundled
    on_path = shutil.which(PROGRAM)
    return Path(on_path) if on_path else None
