"""Unit tests for ster.editor_extension: is turtle-lsp's extension in the editor, and putting it there."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from ster import editor_extension, lsp_setup

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

SERVER = "/opt/ster/turtle-lsp"
COMMAND = "/usr/local/bin/code"
VSCODE = next(e for e in lsp_setup.EDITORS if e.id == "vscode")
CURSOR = next(e for e in lsp_setup.EDITORS if e.id == "cursor")
NPM, NPX = "/node/bin/npm", "/node/bin/npx"


def _done(code: int = 0, out: str = "", err: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess([], code, out, err)


class _Runner:
    """A command runner that answers from a script and remembers what it was asked."""

    def __init__(self, *answers: subprocess.CompletedProcess[str] | OSError) -> None:
        self.answers = list(answers)
        self.calls: list[tuple[list[str], Path | None]] = []

    def __call__(self, argv, cwd=None):  # noqa: ANN001, ANN204
        self.calls.append((list(argv), cwd))
        answer = self.answers.pop(0) if self.answers else _done()
        if isinstance(answer, OSError):
            raise answer
        return answer


def _which(*present: str):  # noqa: ANN202
    return lambda program: f"/node/bin/{program}" if program in present else None


# ── is the extension there? ───────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("listing", "missing"),
    [
        ("ms-python.python\nlocal.turtle-lsp-ster\n", False),
        ("local.turtle-lsp-ster", False),
        ("Local.Turtle-LSP-Ster\n", False),  # an id has no case
        ("ms-python.python\n", True),
        ("", True),
        ("local.turtle-lsp-ster-other\n", True),  # another extension whose id starts the same
        ("xlocal.turtle-lsp-ster\n", True),
        (
            "abhishekkundu25.turtle-language-server\n",
            True,
        ),  # the other turtle-lsp extension is not ster's
    ],
)
def test_the_extension_is_missing_only_when_the_listing_does_not_hold_its_id(
    listing: str, missing: bool
) -> None:
    runner = _Runner(_done(out=listing))

    assert editor_extension.is_missing(COMMAND, runner) is missing
    assert runner.calls == [([COMMAND, "--list-extensions"], None)]


@pytest.mark.parametrize(
    "answer",
    [_done(code=1, out="", err="boom"), OSError("no such file")],
    ids=["fails", "cannot start"],
)
def test_when_the_editor_cannot_say_what_it_has_ster_does_not_call_it_missing(answer) -> None:  # noqa: ANN001
    assert editor_extension.is_missing(COMMAND, _Runner(answer)) is False


def test_the_id_is_the_publisher_and_name_of_the_extension_ster_writes() -> None:
    manifest = json.loads(lsp_setup.extension_files("vscode")["package.json"])

    assert f"{manifest['publisher']}.{manifest['name']}" == editor_extension.EXTENSION_ID


# ── what it needs ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("present", "lacking"),
    [
        (("npm", "npx"), []),
        (("npm",), ["npx"]),
        (("npx",), ["npm"]),
        ((), ["npm", "npx"]),
    ],
)
def test_the_tools_it_lacks_are_named(present: tuple[str, ...], lacking: list[str]) -> None:
    assert editor_extension.missing_tools(_which(*present)) == lacking


# ── putting it there ──────────────────────────────────────────────────────────


def test_setting_up_writes_the_extension_with_the_server_path_and_installs_it(
    tmp_path: Path,
) -> None:
    runner, told = _Runner(), []

    problem = editor_extension.set_up(
        VSCODE, COMMAND, tmp_path, SERVER, told.append, runner, _which("npm", "npx")
    )

    assert problem is None
    manifest = json.loads((tmp_path / "package.json").read_text(encoding="utf-8"))
    assert manifest["contributes"]["configuration"]["properties"]["turtleLsp.serverPath"][
        "default"
    ] == (SERVER)
    assert (tmp_path / "extension.js").is_file()
    vsix = tmp_path / lsp_setup.VSCODE_PACKAGE_FILE
    assert runner.calls == [
        ([NPM, "install", "--no-audit", "--no-fund"], tmp_path),
        ([NPX, "--yes", "@vscode/vsce", "package", "--allow-missing-repository"], tmp_path),
        ([COMMAND, "--install-extension", str(vsix)], None),
    ]


def test_setting_up_says_each_step_as_it_starts(tmp_path: Path) -> None:
    told: list[str] = []

    editor_extension.set_up(
        CURSOR, "/bin/cursor", tmp_path, SERVER, told.append, _Runner(), _which("npm", "npx")
    )

    assert told == [
        "Writing the extension…",
        "Installing its dependencies (npm)…",
        "Building the extension…",
        "Installing it in Cursor…",
    ]


@pytest.mark.parametrize(
    ("failing_step", "label"),
    [(0, "npm install"), (1, "building the extension"), (2, "installing it in VS Code")],
)
def test_a_step_that_fails_stops_the_setup_and_says_which_and_why(
    tmp_path: Path, failing_step: int, label: str
) -> None:
    answers = [_done()] * failing_step + [_done(code=1, out="", err="first\nnpm ERR! offline\n")]
    runner = _Runner(*answers)

    problem = editor_extension.set_up(
        VSCODE, COMMAND, tmp_path, SERVER, lambda _t: None, runner, _which("npm", "npx")
    )

    assert problem == f"{label} failed: npm ERR! offline"
    assert len(runner.calls) == failing_step + 1  # nothing after the failed step was run


def test_a_failure_with_no_message_says_the_exit_code(tmp_path: Path) -> None:
    runner = _Runner(_done(code=3))

    problem = editor_extension.set_up(
        VSCODE, COMMAND, tmp_path, SERVER, lambda _t: None, runner, _which("npm", "npx")
    )

    assert problem == "npm install failed: exit code 3"


def test_a_command_that_cannot_start_says_why(tmp_path: Path) -> None:
    runner = _Runner(OSError("Permission denied"))

    problem = editor_extension.set_up(
        VSCODE, COMMAND, tmp_path, SERVER, lambda _t: None, runner, _which("npm", "npx")
    )

    assert problem == "npm install failed: Permission denied"


def test_without_node_nothing_is_written_or_run(tmp_path: Path) -> None:
    runner = _Runner()

    problem = editor_extension.set_up(
        VSCODE, COMMAND, tmp_path / "x", SERVER, lambda _t: None, runner, _which("npm")
    )

    assert problem == "npx was not found: the extension is built with Node.js (npm and npx)."
    assert runner.calls == []
    assert not (tmp_path / "x").exists()


def test_a_folder_that_cannot_be_written_is_a_problem_not_a_crash(tmp_path: Path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("a file, where the folder should be", encoding="utf-8")

    problem = editor_extension.set_up(
        VSCODE, COMMAND, blocker, SERVER, lambda _t: None, _Runner(), _which("npm", "npx")
    )

    assert problem is not None
    assert problem.startswith("writing the extension failed: ")


def test_the_folder_of_an_editor_is_where_the_manual_steps_write_it(tmp_path: Path) -> None:
    from ster import paths

    assert editor_extension.extension_folder("cursor") == paths.config_dir() / "lsp" / "cursor"
