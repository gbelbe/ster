"""Unit tests for ster.lsp_setup: the editor extensions as text, and the steps that go with them."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest

from ster import lsp_setup

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

SERVER = "/opt/ster/turtle-lsp"
FOLDER = Path("/home/me/.config/ster/lsp/x")


_FORKS = [
    ("cursor", "Cursor", "cursor"),
    ("windsurf", "Windsurf", "windsurf"),
    ("vscodium", "VSCodium", "codium"),
]


def test_the_editors_are_vscode_its_forks_zed_and_neovim_in_that_order() -> None:
    assert [(e.id, e.label) for e in lsp_setup.EDITORS] == [
        ("vscode", "VS Code"),
        ("cursor", "Cursor"),
        ("windsurf", "Windsurf"),
        ("vscodium", "VSCodium"),
        ("zed", "Zed"),
        ("neovim", "Neovim"),
    ]


@pytest.mark.parametrize(("editor", "_label", "_command"), _FORKS)
def test_a_vscode_fork_gets_the_extension_of_vscode(
    editor: str, _label: str, _command: str
) -> None:
    assert lsp_setup.extension_files(editor) == lsp_setup.extension_files("vscode")
    assert set(lsp_setup.extension_files(editor)) == {"package.json", "extension.js"}


@pytest.mark.parametrize(("editor", "label", "command"), _FORKS)
def test_the_steps_of_a_fork_use_its_name_and_its_command(
    editor: str, label: str, command: str
) -> None:
    text = lsp_setup.instructions(editor, SERVER, FOLDER)
    assert f"     {command} --install-extension {FOLDER}/turtle-lsp-ster-0.0.1.vsix" in text
    assert f"3. In {label} settings, set" in text
    assert f"({label} started from the Dock" in text
    assert "VS Code" not in text
    assert "     code --install-extension" not in text


def test_the_steps_of_vscode_are_the_ones_it_always_had() -> None:
    text = lsp_setup.instructions("vscode", SERVER, FOLDER)
    assert f"     code --install-extension {FOLDER}/turtle-lsp-ster-0.0.1.vsix" in text
    assert '3. In VS Code settings, set "turtleLsp.serverPath" to:' in text
    assert "(VS Code started from the Dock does not see your shell's PATH" in text


def test_the_vscode_extension_is_valid_and_starts_the_server_with_no_argument() -> None:
    files = lsp_setup.extension_files("vscode")
    manifest = json.loads(files["package.json"])
    assert manifest["main"] == "./extension.js"
    assert manifest["contributes"]["configuration"]["properties"]["turtleLsp.serverPath"][
        "default"
    ] == (lsp_setup.SERVER_PROGRAM)
    assert lsp_setup.SERVER_PROGRAM == "turtle-lsp"
    assert "args: []" in files["extension.js"]
    assert 'getConfiguration("turtleLsp")' in files["extension.js"]
    assert set(files) == {"package.json", "extension.js"}


def test_the_zed_extension_declares_the_server_for_turtle_and_starts_it_with_no_argument() -> None:
    files = lsp_setup.extension_files("zed")
    manifest = tomllib.loads(files["extension.toml"])
    assert manifest["language_servers"]["turtle-lsp"]["languages"] == ["Turtle"]
    assert tomllib.loads(files["Cargo.toml"])["lib"]["crate-type"] == ["cdylib"]
    assert tomllib.loads(files["languages/turtle/config.toml"])["path_suffixes"] == ["ttl"]
    assert "args: vec![]," in files["src/lib.rs"]
    assert 'LspSettings::for_worktree("turtle-lsp", worktree)' in files["src/lib.rs"]
    assert 'worktree.which("turtle-lsp")' in files["src/lib.rs"]


def test_neovim_and_an_unknown_editor_need_no_extension() -> None:
    assert lsp_setup.extension_files("neovim") == {}
    assert lsp_setup.extension_files("emacs") == {}


def test_extension_files_cannot_be_changed_through_the_copy_given() -> None:
    lsp_setup.extension_files("vscode")["package.json"] = "changed"
    assert lsp_setup.extension_files("vscode")["package.json"] != "changed"


def test_write_extension_writes_every_file_under_its_folder(tmp_path: Path) -> None:
    written = lsp_setup.write_extension("zed", tmp_path / "zed")
    expected = lsp_setup.extension_files("zed")
    assert sorted(p.relative_to(tmp_path / "zed").as_posix() for p in written) == sorted(expected)
    for relative, text in expected.items():
        assert (tmp_path / "zed" / relative).read_text(encoding="utf-8") == text


def test_write_extension_replaces_what_an_earlier_one_wrote(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text("old", encoding="utf-8")
    lsp_setup.write_extension("vscode", tmp_path)
    assert (tmp_path / "package.json").read_text(encoding="utf-8") != "old"


def test_write_extension_writes_nothing_for_neovim(tmp_path: Path) -> None:
    assert lsp_setup.write_extension("neovim", tmp_path / "n") == []
    assert not (tmp_path / "n").exists()


@pytest.mark.parametrize(
    ("editor", "words"),
    [
        (
            "vscode",
            ["npm install", f"{FOLDER}/turtle-lsp-ster-0.0.1.vsix", '"turtleLsp.serverPath"'],
        ),
        (
            "zed",
            ["zed: install dev extension", f'"turtle-lsp": {{ "binary": {{ "path": "{SERVER}"'],
        ),
        ("neovim", ["vim.lsp.start", f'cmd = {{ "{SERVER}" }}']),
    ],
)
def test_the_steps_name_the_server_and_what_the_editor_needs(editor: str, words: list[str]) -> None:
    text = lsp_setup.instructions(editor, SERVER, FOLDER)
    assert f"The server: {SERVER}" in text
    for word in words:
        assert word in text
    assert "cannot stop a save" in text


@pytest.mark.parametrize("editor", [e.id for e in lsp_setup.EDITORS])
def test_without_the_server_the_steps_say_it_is_missing_and_use_its_name(editor: str) -> None:
    text = lsp_setup.instructions(editor, None, FOLDER)
    assert "was not found" in text
    assert "turtle-lsp/releases" in text
    assert "The server:" not in text
    assert lsp_setup.SERVER_PROGRAM in text


def test_only_the_editors_that_need_an_extension_name_its_folder() -> None:
    assert str(FOLDER) in lsp_setup.instructions("vscode", SERVER, FOLDER)
    assert str(FOLDER) in lsp_setup.instructions("zed", SERVER, FOLDER)
    assert str(FOLDER) not in lsp_setup.instructions("neovim", SERVER, FOLDER)


def test_the_vscode_extension_starts_with_vscode_not_only_in_a_folder_that_holds_a_project_file() -> (
    None
):
    # Root cause of "nothing shows in VS Code": it woke only for a workspace holding ontology.yml.
    manifest = json.loads(lsp_setup.extension_files("vscode")["package.json"])
    assert manifest["activationEvents"] == ["onStartupFinished"]


@pytest.mark.parametrize("editor", [e.id for e in lsp_setup.EDITORS])
def test_the_steps_say_no_project_file_is_needed_regression(editor: str) -> None:
    # The setup used to demand an ontology.yml and offer to create one; turtle-lsp checks any folder.
    text = lsp_setup.instructions(editor, SERVER, FOLDER)
    assert "No project file is needed" in text
    assert "ontology.yml" not in text
    assert "Pressing e in ster" not in text


def test_neovim_starts_the_server_in_any_folder_not_only_where_a_project_file_is() -> None:
    text = lsp_setup.instructions("neovim", SERVER, FOLDER)
    assert (
        'vim.fs.root(args.buf, { "turtle-lsp.json", ".git" }) or vim.fs.dirname(args.file)' in text
    )
    assert "if root then" not in text


def test_the_server_path_is_the_default_of_the_extension_when_it_is_known() -> None:
    manifest = json.loads(lsp_setup.extension_files("vscode", SERVER)["package.json"])

    assert manifest["contributes"]["configuration"]["properties"]["turtleLsp.serverPath"][
        "default"
    ] == (SERVER)


def test_a_server_path_with_quotes_stays_a_valid_default() -> None:
    odd = 'C:\\Program Files\\"ster"\\turtle-lsp.exe'

    manifest = json.loads(lsp_setup.extension_files("vscode", odd)["package.json"])

    assert manifest["contributes"]["configuration"]["properties"]["turtleLsp.serverPath"][
        "default"
    ] == (odd)


def test_other_editors_get_the_same_files_whatever_the_server_path() -> None:
    assert lsp_setup.extension_files("zed", SERVER) == lsp_setup.extension_files("zed")
    assert lsp_setup.extension_files("neovim", SERVER) == {}


def test_write_extension_carries_the_server_path_into_the_files(tmp_path: Path) -> None:
    lsp_setup.write_extension("vscode", tmp_path, SERVER)

    manifest = json.loads((tmp_path / "package.json").read_text(encoding="utf-8"))
    assert manifest["contributes"]["configuration"]["properties"]["turtleLsp.serverPath"][
        "default"
    ] == (SERVER)


def test_the_package_file_is_the_one_the_steps_install() -> None:
    assert lsp_setup.VSCODE_PACKAGE_FILE == "turtle-lsp-ster-0.0.1.vsix"
    assert f"{FOLDER}/{lsp_setup.VSCODE_PACKAGE_FILE}" in lsp_setup.instructions(
        "vscode", SERVER, FOLDER
    )


@pytest.mark.parametrize("editor", lsp_setup.EDITORS)
def test_an_editor_is_found_by_its_label(editor: lsp_setup.Editor) -> None:
    assert lsp_setup.editor_by_label(editor.label) is editor


def test_an_unknown_label_is_no_editor() -> None:
    assert lsp_setup.editor_by_label("Emacs") is None
