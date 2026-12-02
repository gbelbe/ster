"""Opening a folder in a code editor: the way from ster to an editor that shows the toolkit's findings in .ttl files.

ster edits Turtle through its model; an editor edits the text. Handing the project folder to VS Code or Zed lets the
person work on the files there, with the toolkit's language server (see ``lsp_setup``) marking the problems, while
ster follows the files on disk. The editor is the first of :data:`CODE_EDITORS` whose command is on ``PATH``.
"""

from __future__ import annotations

import shutil
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path

NOT_FOUND = "No code editor found: neither the `code` (VS Code) nor the `zed` command is on PATH."


@dataclass(frozen=True)
class CodeEditor:
    """A code editor that opens a folder when its command is given one."""

    program: str
    label: str


@dataclass(frozen=True)
class FoundEditor:
    """A code editor and where its command is."""

    label: str
    command: str


CODE_EDITORS = (CodeEditor("code", "VS Code"), CodeEditor("zed", "Zed"))


def find_editor() -> FoundEditor | None:
    """The first code editor whose command is on ``PATH``, or None."""
    for editor in CODE_EDITORS:
        command = shutil.which(editor.program)
        if command:
            return FoundEditor(editor.label, command)
    return None


def open_folder(editor: FoundEditor, folder: Path) -> None:
    """Start *editor* on *folder* and return at once; the editor's command is left to finish on its own.

    Raises ``OSError`` when the command cannot be started.
    """
    process = subprocess.Popen(  # noqa: S603  # the command is one found on PATH, the folder is passed as an argument
        [editor.command, str(folder)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    threading.Thread(
        target=process.wait, daemon=True
    ).start()  # so the finished command is not left as a zombie
