"""Unit tests for ster.lsp_setup: the editor extensions as text, and the steps that go with them."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest

from ster import lsp_setup

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

SERVER = "/opt/skai/skai-ontology-toolkit"
FOLDER = Path("/home/me/.config/ster/lsp/x")


def test_the_editors_are_vscode_zed_and_neovim_in_that_order() -> None:
    assert [(e.id, e.label) for e in lsp_setup.EDITORS] == [
        ("vscode", "VS Code"),
        ("zed", "Zed"),
        ("neovim", "Neovim"),
    ]


def test_the_vscode_extension_is_valid_and_starts_the_server_with_lsp() -> None:
    files = lsp_setup.extension_files("vscode")
    manifest = json.loads(files["package.json"])
    assert manifest["main"] == "./extension.js"
    assert manifest["contributes"]["configuration"]["properties"]["skai.serverPath"]["default"] == (
        lsp_setup.SERVER_PROGRAM
    )
    assert 'args: ["lsp"]' in files["extension.js"]
    assert set(files) == {"package.json", "extension.js"}


def test_the_zed_extension_declares_the_server_for_turtle_and_starts_it_with_lsp() -> None:
    files = lsp_setup.extension_files("zed")
    manifest = tomllib.loads(files["extension.toml"])
    assert manifest["language_servers"]["skai"]["languages"] == ["Turtle"]
    assert tomllib.loads(files["Cargo.toml"])["lib"]["crate-type"] == ["cdylib"]
    assert tomllib.loads(files["languages/turtle/config.toml"])["path_suffixes"] == ["ttl"]
    assert 'args: vec!["lsp".to_string()]' in files["src/lib.rs"]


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


def test_find_server_answers_what_is_on_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lsp_setup.shutil, "which", lambda name: f"/bin/{name}")
    assert lsp_setup.find_server() == "/bin/skai-ontology-toolkit"
    monkeypatch.setattr(lsp_setup.shutil, "which", lambda name: None)
    assert lsp_setup.find_server() is None


@pytest.mark.parametrize(
    ("editor", "words"),
    [
        ("vscode", ["npm install", f"{FOLDER}/skai-ontology-0.0.1.vsix", '"skai.serverPath"']),
        ("zed", ["zed: install dev extension", f'"path": "{SERVER}"']),
        ("neovim", ["vim.lsp.start", f'cmd = {{ "{SERVER}", "lsp" }}']),
    ],
)
def test_the_steps_name_the_server_and_what_the_editor_needs(editor: str, words: list[str]) -> None:
    text = lsp_setup.instructions(editor, SERVER, FOLDER)
    assert f"The server: {SERVER}" in text
    for word in words:
        assert word in text
    assert "cannot stop a save" in text


@pytest.mark.parametrize("editor", ["vscode", "zed", "neovim"])
def test_without_the_server_the_steps_say_it_is_missing_and_use_its_name(editor: str) -> None:
    text = lsp_setup.instructions(editor, None, FOLDER)
    assert "was not found on PATH" in text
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


def test_the_project_file_checks_every_ttl_file_under_the_folder() -> None:
    text = lsp_setup.project_file_text("antenne")
    assert text == (
        "version: 1\nproject:\n  name: \"antenne\"\nsources:\n  turtle:\n    - '**/*.ttl'\n"
    )


@pytest.mark.parametrize("name", ["my: onto", "it's #1", 'say "hi"', "caf\u00e9"])
def test_the_project_file_is_valid_yaml_whatever_the_folder_is_called(name: str) -> None:
    yaml = pytest.importorskip(
        "yaml"
    )  # only to read the text back; the toolkit reads it in production
    loaded = yaml.safe_load(lsp_setup.project_file_text(name))
    assert loaded["project"]["name"] == name
    assert loaded["sources"]["turtle"] == ["**/*.ttl"]


def test_write_project_file_names_the_project_after_the_folder(tmp_path: Path) -> None:
    folder = tmp_path / "antenne"
    folder.mkdir()

    written = lsp_setup.write_project_file(folder)

    assert written == folder / "ontology.yml"
    assert written.read_text(encoding="utf-8") == lsp_setup.project_file_text("antenne")


def test_has_project_file_is_true_only_for_a_file_of_that_name(tmp_path: Path) -> None:
    assert lsp_setup.has_project_file(tmp_path) is False
    (tmp_path / "ontology.yml").mkdir()  # a folder of that name is not the project file
    assert lsp_setup.has_project_file(tmp_path) is False
    (tmp_path / "ontology.yml").rmdir()
    (tmp_path / "ontology.yml").write_text("version: 1\n")
    assert lsp_setup.has_project_file(tmp_path) is True


@pytest.mark.parametrize("editor", ["vscode", "zed", "neovim"])
def test_the_steps_say_the_toolkit_needs_a_project_file_and_that_ctrl_e_offers_one(
    editor: str,
) -> None:
    text = lsp_setup.instructions(editor, SERVER, FOLDER)
    assert "reads only a folder that holds ontology.yml" in text
    assert "Pressing e in ster" in text
