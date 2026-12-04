"""Unit tests for ster.editor_launch: which code editor is found, and how a folder is handed to it."""

from __future__ import annotations

import os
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
    monkeypatch.setattr(
        editor_launch, "APPLICATION_FOLDERS", ()
    )  # a real application here must not answer
    return folder


_EDITORS = [
    ("code", "VS Code", ("Visual Studio Code.app/Contents/Resources/app/bin/code",)),
    (
        "cursor",
        "Cursor",
        (
            "Cursor.app/Contents/Resources/app/bin/cursor",
            # Regression: Cursor's current release installs as "Grok Build.app", so the old name alone missed it.
            "Grok Build.app/Contents/Resources/app/bin/cursor",
        ),
    ),
    ("windsurf", "Windsurf", ("Windsurf.app/Contents/Resources/app/bin/windsurf",)),
    ("codium", "VSCodium", ("VSCodium.app/Contents/Resources/app/bin/codium",)),
    ("zed", "Zed", ("Zed.app/Contents/MacOS/cli",)),
]
_APP_PATHS = [(program, label, relative) for program, label, apps in _EDITORS for relative in apps]


def test_the_editors_are_vscode_cursor_windsurf_vscodium_then_zed() -> None:
    assert [(e.program, e.label, e.in_applications) for e in editor_launch.CODE_EDITORS] == _EDITORS


def test_no_editor_is_found_when_no_command_is_on_path(commands: Path) -> None:
    assert editor_launch.find_editors() == []


@pytest.mark.parametrize(("program", "label", "_app"), _EDITORS)
def test_an_editor_alone_on_path_is_the_only_one_found(
    commands: Path, program: str, label: str, _app: str
) -> None:
    command = _command(commands, program)

    assert editor_launch.find_editors() == [editor_launch.FoundEditor(label, str(command))]


def test_every_editor_on_path_is_found_in_the_order_of_the_list(commands: Path) -> None:
    for program in ("zed", "codium", "cursor", "code"):  # written in another order than the list
        _command(commands, program)

    assert [e.label for e in editor_launch.find_editors()] == [
        "VS Code",
        "Cursor",
        "VSCodium",
        "Zed",
    ]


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


def test_the_message_for_no_editor_names_every_command() -> None:
    for program, label, _app in _EDITORS:
        assert f"`{program}`" in editor_launch.NOT_FOUND
        assert label in editor_launch.NOT_FOUND


def _application(applications: Path, relative: str, *, runnable: bool = True) -> Path:
    command = applications / relative
    command.parent.mkdir(parents=True)
    command.write_text("#!/bin/sh\n")
    command.chmod(0o755 if runnable else 0o644)
    return command


CODE_APP = _EDITORS[0][2][0]
ZED_APP = _EDITORS[4][2][0]


@pytest.mark.usefixtures("commands")
def test_an_editor_only_inside_an_application_is_not_found_on_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    applications = tmp_path / "Applications"
    _application(applications, CODE_APP)
    monkeypatch.setattr(editor_launch, "APPLICATION_FOLDERS", (applications,))

    assert editor_launch.find_editors() == []


@pytest.mark.parametrize(("program", "label", "relative"), _APP_PATHS)
@pytest.mark.usefixtures("commands")
def test_an_editor_installed_as_an_application_is_found_with_the_name_its_command_should_have(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    program: str,
    label: str,
    relative: str,
) -> None:
    applications = tmp_path / "Applications"
    command = _application(applications, relative)
    monkeypatch.setattr(editor_launch, "APPLICATION_FOLDERS", (tmp_path / "nowhere", applications))

    assert editor_launch.find_installed_editor() == editor_launch.InstalledEditor(
        program, label, str(command)
    )


@pytest.mark.usefixtures("commands")
def test_vscode_is_preferred_to_zed_when_both_are_installed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    applications = tmp_path / "Applications"
    _application(applications, ZED_APP)
    code = _application(applications, CODE_APP)
    monkeypatch.setattr(editor_launch, "APPLICATION_FOLDERS", (applications,))

    installed = editor_launch.find_installed_editor()

    assert installed is not None
    assert installed.command == str(code)


@pytest.mark.usefixtures("commands")
def test_a_command_in_an_application_that_cannot_be_run_is_not_installed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    applications = tmp_path / "Applications"
    _application(applications, ZED_APP, runnable=False)
    monkeypatch.setattr(editor_launch, "APPLICATION_FOLDERS", (applications,))

    assert editor_launch.find_installed_editor() is None


@pytest.mark.usefixtures("commands")
def test_nothing_is_installed_when_there_is_no_application_folder() -> None:
    assert editor_launch.find_installed_editor() is None


INSTALLED = editor_launch.InstalledEditor(
    "code", "VS Code", "/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code"
)


def test_the_command_links_into_a_folder_of_the_persons_own_that_is_on_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    mine = tmp_path / "bin"
    mine.mkdir()
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("PATH", f"/usr/bin{os.pathsep}{mine}")

    assert (
        editor_launch.add_to_path_command(INSTALLED) == f'ln -s "{INSTALLED.command}" "{mine}/code"'
    )


def test_the_command_skips_folders_that_are_missing_outside_home_or_not_writable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    home = tmp_path / "home"
    (home / "locked").mkdir(parents=True)
    (home / "locked").chmod(0o555)
    (home / "good").mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.setenv(
        "PATH",
        os.pathsep.join(
            ["", str(home / "absent"), str(outside), str(home / "locked"), str(home / "good")]
        ),
    )
    try:
        assert editor_launch.add_to_path_command(INSTALLED).endswith(f'"{home / "good" / "code"}"')
    finally:
        (home / "locked").chmod(0o755)


def test_the_command_needs_sudo_in_the_system_folder_when_none_of_the_persons_is_on_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("PATH", "/usr/bin")

    assert editor_launch.add_to_path_command(INSTALLED) == (
        f'sudo ln -s "{INSTALLED.command}" "/usr/local/bin/code"'
    )


def test_the_steps_name_the_editor_its_command_and_the_command_to_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("PATH", "/usr/bin")

    steps = editor_launch.not_on_path_steps(INSTALLED)

    assert steps.startswith("VS Code is installed, but its `code` command is not on PATH")
    assert "press e again" in steps
    assert steps.endswith("    " + editor_launch.add_to_path_command(INSTALLED))
