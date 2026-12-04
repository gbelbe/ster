"""Opening a folder in a code editor: the way from ster to an editor that shows turtle-lsp's findings in .ttl files.

ster edits Turtle through its model; an editor edits the text. Handing the project folder to VS Code or Zed lets the
person work on the files there, with turtle-lsp's language server (see ``lsp_setup``) marking the problems, while
ster follows the files on disk. The editors are those of :data:`CODE_EDITORS` whose command is on ``PATH``
(:func:`find_editors`); when several are there the person says which one.

On a Mac an editor is often installed as an application with its command never put on ``PATH``. ster does not start
it from inside the application: it finds it there (:func:`find_installed_editor`) and tells the person the one command
that puts it on ``PATH`` (:func:`not_on_path_steps`), so the editor is found the same way from then on, by ster and by
every other program.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path

from . import paths

SYSTEM_BIN = Path(
    "/usr/local/bin"
)  # where a command goes when no folder of the person's own is on PATH


@dataclass(frozen=True)
class CodeEditor:
    """A code editor that opens a folder when its command is given one.

    *in_applications* is where that command is inside the macOS application, from the Applications folder: one
    path for each name the application has had (Cursor's current release installs as "Grok Build.app").
    """

    program: str
    label: str
    in_applications: tuple[str, ...]


@dataclass(frozen=True)
class FoundEditor:
    """A code editor and where its command is."""

    label: str
    command: str


@dataclass(frozen=True)
class InstalledEditor:
    """A code editor installed as an application, with *command* inside it and *program* the name it should have on PATH."""

    program: str
    label: str
    command: str


CODE_EDITORS = (
    CodeEditor("code", "VS Code", ("Visual Studio Code.app/Contents/Resources/app/bin/code",)),
    CodeEditor(
        "cursor",
        "Cursor",
        (
            "Cursor.app/Contents/Resources/app/bin/cursor",
            "Grok Build.app/Contents/Resources/app/bin/cursor",
        ),
    ),
    CodeEditor("windsurf", "Windsurf", ("Windsurf.app/Contents/Resources/app/bin/windsurf",)),
    CodeEditor("codium", "VSCodium", ("VSCodium.app/Contents/Resources/app/bin/codium",)),
    CodeEditor("zed", "Zed", ("Zed.app/Contents/MacOS/cli",)),
)
NOT_FOUND = (
    "No code editor found: "
    + ", ".join(editor.label for editor in CODE_EDITORS)
    + " are not installed, or their commands ("
    + ", ".join(f"`{editor.program}`" for editor in CODE_EDITORS)
    + ") are not on PATH."
)
APPLICATION_FOLDERS = (Path("/Applications"), paths.home() / "Applications")


def find_editors() -> list[FoundEditor]:
    """Every code editor whose command is on ``PATH``, in the order of :data:`CODE_EDITORS`."""
    found = []
    for editor in CODE_EDITORS:
        command = shutil.which(editor.program)
        if command:
            found.append(FoundEditor(editor.label, command))
    return found


def find_installed_editor() -> InstalledEditor | None:
    """The first code editor installed as an application whose command can be run, or None."""
    for editor in CODE_EDITORS:
        for folder in APPLICATION_FOLDERS:
            for relative in editor.in_applications:
                inside = folder / relative
                if inside.is_file() and os.access(inside, os.X_OK):
                    return InstalledEditor(editor.program, editor.label, str(inside))
    return None


def _own_folder_on_path() -> Path | None:
    """A folder of the person's own that is on ``PATH`` and can be written to, or None."""
    home = paths.home()
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        folder = Path(entry)
        if entry and folder.is_dir() and folder.is_relative_to(home) and os.access(folder, os.W_OK):
            return folder
    return None


def add_to_path_command(editor: InstalledEditor) -> str:
    """The command that makes *editor*'s command available on ``PATH``: a link in a folder of the person's own
    that is already on it, or else in :data:`SYSTEM_BIN`, which needs ``sudo``."""
    own = _own_folder_on_path()
    if own is not None:
        return f'ln -s "{editor.command}" "{own / editor.program}"'
    return f'sudo ln -s "{editor.command}" "{SYSTEM_BIN / editor.program}"'


def not_on_path_steps(editor: InstalledEditor) -> str:
    """What to tell the person when *editor* is installed but its command is not on ``PATH``."""
    return (
        f"{editor.label} is installed, but its `{editor.program}` command is not on PATH, so ster cannot start it.\n\n"
        "Run this in a terminal, then press e again:\n\n"
        f"    {add_to_path_command(editor)}"
    )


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
