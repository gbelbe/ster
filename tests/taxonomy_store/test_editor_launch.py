"""Unit tests for ster.editor_launch: which code editor is found, and how a folder is handed to it."""

from __future__ import annotations

import stat
import time
from pathlib import Path

import pytest

from ster import editor_launch

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests


def _command(folder: Path, name: str) -> Path:
    command = folder / name
    # Written whole, then moved into place: a file that exists is a file that is complete.
    command.write_text(
        '#!/bin/sh\nprintf \'%s\' "$1" > "$0.tmp" && /bin/mv "$0.tmp" "$0.started"\n'
    )
    command.chmod(command.stat().st_mode | stat.S_IXUSR)
    return command


@pytest.fixture
def commands(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A folder that is the whole of PATH."""
    folder = tmp_path / "commands"
    folder.mkdir()
    monkeypatch.setenv("PATH", str(folder))
    return folder


def test_the_editors_are_vscode_then_zed() -> None:
    assert [(e.program, e.label) for e in editor_launch.CODE_EDITORS] == [
        ("code", "VS Code"),
        ("zed", "Zed"),
    ]


def test_no_editor_is_found_when_neither_command_is_on_path(commands: Path) -> None:
    assert editor_launch.find_editor() is None


def test_zed_is_found_when_only_zed_is_there(commands: Path) -> None:
    zed = _command(commands, "zed")

    assert editor_launch.find_editor() == editor_launch.FoundEditor("Zed", str(zed))


def test_vscode_is_preferred_when_both_are_there(commands: Path) -> None:
    code = _command(commands, "code")
    _command(commands, "zed")

    assert editor_launch.find_editor() == editor_launch.FoundEditor("VS Code", str(code))


def test_open_folder_gives_the_folder_as_the_one_argument(commands: Path, tmp_path: Path) -> None:
    code = _command(commands, "code")

    editor_launch.open_folder(editor_launch.FoundEditor("VS Code", str(code)), tmp_path)

    started = Path(f"{code}.started")
    deadline = time.monotonic() + 10
    while not started.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    assert started.read_text() == str(tmp_path)


def test_open_folder_raises_when_the_command_cannot_be_started(tmp_path: Path) -> None:
    missing = editor_launch.FoundEditor("VS Code", str(tmp_path / "no-such-command"))

    with pytest.raises(OSError):
        editor_launch.open_folder(missing, tmp_path)


def test_the_message_for_no_editor_names_both_commands() -> None:
    assert "`code`" in editor_launch.NOT_FOUND
    assert "`zed`" in editor_launch.NOT_FOUND
