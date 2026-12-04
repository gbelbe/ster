"""Putting turtle-lsp's extension into a VS Code editor: is it there, and if not, write it, build it and install it.

VS Code and the editors built on it show a language server's findings only through an extension, and ster's
(``lsp_setup``) is built with Node.js. :func:`is_missing` asks the editor what it has; :func:`set_up` does what the
manual steps of Settings ▸ "Language server for .ttl files…" say, one command at a time, and stops at the first that
fails with the reason. Each command is given as a list, never through a shell, and the program of the editor is the
one found on ``PATH``.
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

from . import lsp_setup, paths

EXTENSION_ID = "local.turtle-lsp-ster"  # publisher.name of the extension lsp_setup writes
_TOOLS = ("npm", "npx")
_NODE_MISSING = "{tool} was not found: the extension is built with Node.js (npm and npx)."
_TIMEOUT_S = 600  # `npm install` fetches from the network

Runner = Callable[[Sequence[str], "Path | None"], "subprocess.CompletedProcess[str]"]
Which = Callable[
    [str], "str | None"
]  # shutil.which, looked up when used, so a caller can stand in for it


def run_command(argv: Sequence[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    """Run *argv* to its end, with no input, and keep what it printed."""
    return subprocess.run(  # noqa: S603  # a program found on PATH and arguments ster built, no shell
        list(argv),
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=_TIMEOUT_S,
        check=False,
    )


def extension_folder(editor_id: str) -> Path:
    """Where the extension of *editor_id* is written: the folder the manual steps name too."""
    return paths.config_dir() / "lsp" / editor_id


def is_missing(command: str, run: Runner = run_command) -> bool:
    """True when the editor answers and its extensions do not include ster's.

    An editor that cannot say what it has is not called missing it: the person is not asked to set up
    what ster cannot check.
    """
    try:
        done = run([command, "--list-extensions"], None)
    except (OSError, subprocess.SubprocessError):
        return False
    if done.returncode != 0:
        return False
    return EXTENSION_ID not in {line.strip().lower() for line in done.stdout.splitlines()}


def missing_tools(which: Which | None = None) -> list[str]:
    """The Node.js tools the build needs that are not on ``PATH``."""
    find = which or shutil.which
    return [tool for tool in _TOOLS if find(tool) is None]


def _why(done: subprocess.CompletedProcess[str]) -> str:
    """The last line the command said, or its exit code when it said nothing."""
    lines = [
        line.strip() for line in (done.stderr or done.stdout or "").splitlines() if line.strip()
    ]
    return lines[-1] if lines else f"exit code {done.returncode}"


def set_up(  # noqa: PLR0913  # the editor, where its program is, where to write, the server, who to tell, how to run
    editor: lsp_setup.Editor,
    command: str,
    folder: Path,
    server: str | None,
    progress: Callable[[str], None],
    run: Runner = run_command,
    which: Which | None = None,
) -> str | None:
    """Write the extension of *editor* into *folder*, build it and install it with *command*.

    *progress* is told what is about to happen. Returns None when it is installed, otherwise why it is not.
    """
    find = which or shutil.which
    if missing := missing_tools(find):
        return _NODE_MISSING.format(tool=missing[0])
    progress("Writing the extension…")
    try:
        lsp_setup.write_extension(editor.id, folder, server)
    except OSError as error:
        return f"writing the extension failed: {error}"
    npm, npx = find("npm") or "npm", find("npx") or "npx"
    vsix = folder / lsp_setup.VSCODE_PACKAGE_FILE
    steps: list[tuple[str, str, list[str], Path | None]] = [
        (
            "Installing its dependencies (npm)…",
            "npm install",
            [npm, "install", "--no-audit", "--no-fund"],
            folder,
        ),
        (
            "Building the extension…",
            "building the extension",
            [npx, "--yes", "@vscode/vsce", "package", "--allow-missing-repository"],
            folder,
        ),
        (
            f"Installing it in {editor.label}…",
            f"installing it in {editor.label}",
            [command, "--install-extension", str(vsix)],
            None,
        ),
    ]
    for message, label, argv, cwd in steps:
        progress(message)
        try:
            done = run(argv, cwd)
        except (OSError, subprocess.SubprocessError) as error:
            return f"{label} failed: {error}"
        if done.returncode != 0:
            return f"{label} failed: {_why(done)}"
    return None
