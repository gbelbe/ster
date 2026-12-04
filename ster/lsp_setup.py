"""Setting up an editor to show the findings of turtle-lsp in .ttl files.

turtle-lsp, run with no argument, is a language server: the editor starts it as a child process, speaks to it on
its standard input and output, and stops it when the editor closes. ster starts nothing. The program is the one the
ster wheel carries, so a person who has ster has it. It needs no project file: it checks any folder, and a
``turtle-lsp.json`` in the folder only changes its rules. VS Code and Zed do not run a language server from a setting
alone; each needs a small extension. This module holds those extensions as text, writes them where the person can
build them, and writes the steps that go with each editor.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

SERVER_PROGRAM = "turtle-lsp"
_PACKAGE_JSON = "package.json"
VSCODE_PACKAGE_FILE = (
    "turtle-lsp-ster-0.0.1.vsix"  # what `vsce package` names the VS Code extension it builds
)
VSCODE = "vscode"
CURSOR = "cursor"
WINDSURF = "windsurf"
VSCODIUM = "vscodium"
ZED = "zed"
NEOVIM = "neovim"


@dataclass(frozen=True)
class Editor:
    """An editor the setup is written for.

    *family* is the editor whose extension and steps it shares (Cursor, Windsurf and VSCodium are VS Code forks);
    *command* is the program that installs an extension in it, for the editors that have one.
    """

    id: str
    label: str
    family: str
    command: str = ""


EDITORS = (
    Editor(VSCODE, "VS Code", VSCODE, "code"),
    Editor(CURSOR, "Cursor", VSCODE, "cursor"),
    Editor(WINDSURF, "Windsurf", VSCODE, "windsurf"),
    Editor(VSCODIUM, "VSCodium", VSCODE, "codium"),
    Editor(ZED, "Zed", ZED),
    Editor(NEOVIM, "Neovim", NEOVIM),
)
_BY_ID = {editor.id: editor for editor in EDITORS}
_BY_LABEL = {editor.label: editor for editor in EDITORS}


def editor_by_label(label: str) -> Editor | None:
    """The editor called *label* ("VS Code", "Cursor"…), or None; ster's code editors carry the same names."""
    return _BY_LABEL.get(label)


_VSCODE_PACKAGE = """\
{
  "name": "turtle-lsp-ster",
  "displayName": "Turtle (turtle-lsp)",
  "description": "Shows the findings of turtle-lsp in .ttl files.",
  "version": "0.0.1",
  "publisher": "local",
  "engines": { "vscode": "^1.80.0" },
  "main": "./extension.js",
  "activationEvents": ["onStartupFinished"],
  "contributes": {
    "languages": [{ "id": "turtle", "aliases": ["Turtle"], "extensions": [".ttl"] }],
    "configuration": {
      "title": "Turtle (turtle-lsp)",
      "properties": {
        "turtleLsp.serverPath": {
          "type": "string",
          "default": __SERVER__,
          "description": "The turtle-lsp program. Use the full path when VS Code does not find it on PATH."
        }
      }
    }
  },
  "dependencies": { "vscode-languageclient": "^9.0.1" }
}
"""

_VSCODE_EXTENSION = """\
const vscode = require("vscode");
const { LanguageClient } = require("vscode-languageclient/node");

let client;

exports.activate = function activate() {
  const command = vscode.workspace.getConfiguration("turtleLsp").get("serverPath");
  client = new LanguageClient(
    "turtle-lsp",
    "Turtle (turtle-lsp)",
    { command, args: [] },
    { documentSelector: [{ scheme: "file", pattern: "**/*.ttl" }] }
  );
  return client.start();
};

exports.deactivate = function deactivate() {
  return client ? client.stop() : undefined;
};
"""

_ZED_MANIFEST = """\
id = "turtle-lsp-ster"
name = "Turtle (turtle-lsp)"
description = "Shows the findings of turtle-lsp in .ttl files."
version = "0.0.1"
schema_version = 1
authors = ["local"]
repository = "https://example.invalid/turtle-lsp-ster-zed"

[language_servers.turtle-lsp]
name = "turtle-lsp"
languages = ["Turtle"]
"""

_ZED_LANGUAGE = """\
name = "Turtle"
path_suffixes = ["ttl"]
line_comments = ["# "]
"""

_ZED_CARGO = """\
[package]
name = "turtle-lsp-ster-zed"
version = "0.0.1"
edition = "2021"

[lib]
path = "src/lib.rs"
crate-type = ["cdylib"]

[dependencies]
zed_extension_api = "0.7.0"
"""

_ZED_SOURCE = """\
use zed_extension_api::{self as zed, settings::LspSettings, LanguageServerId, Result};

struct TurtleLspSter;

impl zed::Extension for TurtleLspSter {
    fn new() -> Self {
        TurtleLspSter
    }

    fn language_server_command(
        &mut self,
        _id: &LanguageServerId,
        worktree: &zed::Worktree,
    ) -> Result<zed::Command> {
        // A path set in Zed's settings wins: lsp > turtle-lsp > binary > path.
        let configured = LspSettings::for_worktree("turtle-lsp", worktree)
            .ok()
            .and_then(|settings| settings.binary)
            .and_then(|binary| binary.path);
        let command = match configured {
            Some(path) => path,
            None => worktree.which("turtle-lsp").ok_or_else(|| {
                "turtle-lsp was not found on PATH; set lsp.turtle-lsp.binary.path in Zed's settings"
                    .to_string()
            })?,
        };
        Ok(zed::Command {
            command,
            args: vec![],
            env: Default::default(),
        })
    }
}

zed::register_extension!(TurtleLspSter);
"""

_EXTENSIONS: dict[str, dict[str, str]] = {
    VSCODE: {_PACKAGE_JSON: _VSCODE_PACKAGE, "extension.js": _VSCODE_EXTENSION},
    ZED: {
        "extension.toml": _ZED_MANIFEST,
        "Cargo.toml": _ZED_CARGO,
        "src/lib.rs": _ZED_SOURCE,
        "languages/turtle/config.toml": _ZED_LANGUAGE,
    },
}

_NEOVIM_SNIPPET = """\
vim.api.nvim_create_autocmd("FileType", {
  pattern = "turtle",
  callback = function(args)
    local root = vim.fs.root(args.buf, { "turtle-lsp.json", ".git" }) or vim.fs.dirname(args.file)
    vim.lsp.start({ name = "turtle-lsp", cmd = { "%s" }, root_dir = root })
  end,
})"""

_NO_SERVER = (
    f"{SERVER_PROGRAM} was not found. It comes with the ster release wheels; a ster installed from source has it "
    "only when it was built with the program (see the README), or when it is on PATH. Install it from "
    "https://github.com/abhishekkundu25/turtle-lsp/releases, then open this window again so the steps below carry "
    "its path."
)


def extension_files(editor_id: str, server: str | None = None) -> dict[str, str]:
    """The files of the extension an editor needs, by path inside its folder; none for an editor that needs none.

    *server* is the full path of the turtle-lsp program: VS Code's extension takes it as the default of its
    ``turtleLsp.serverPath`` setting, so no setting has to be written (an editor started from the Dock does not
    see the shell's PATH). Without it the default is the program's name.
    """
    editor = _BY_ID.get(editor_id)
    files = dict(_EXTENSIONS.get(editor.family, {})) if editor else {}
    if _PACKAGE_JSON in files:
        files[_PACKAGE_JSON] = files[_PACKAGE_JSON].replace(
            "__SERVER__", json.dumps(server or SERVER_PROGRAM)
        )
    return files


def write_extension(editor_id: str, folder: Path, server: str | None = None) -> list[Path]:
    """Write the extension of *editor_id* into *folder* and return the files written."""
    written = []
    for relative, text in extension_files(editor_id, server).items():
        target = folder / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        written.append(target)
    return written


def _server_line(server: str | None) -> str:
    return f"The server: {server}" if server else _NO_SERVER


def _vscode_steps(server: str | None, folder: Path, editor: Editor) -> str:
    return "\n".join(
        [
            _server_line(server),
            f"ster wrote a small extension in: {folder}",
            "",
            "1. In a terminal, build the extension (it needs Node.js):",
            f"     cd {folder}",
            "     npm install",
            "     npx @vscode/vsce package --allow-missing-repository",
            "2. Install it:",
            f"     {editor.command} --install-extension {folder}/{VSCODE_PACKAGE_FILE}",
            f'3. In {editor.label} settings, set "turtleLsp.serverPath" to:',
            f"     {server or SERVER_PROGRAM}",
            f"   ({editor.label} started from the Dock does not see your shell's PATH, so give the full path.)",
            "4. Open the folder with the .ttl files, then open one.",
        ]
    )


def _zed_steps(server: str | None, folder: Path) -> str:
    return "\n".join(
        [
            _server_line(server),
            f"ster wrote a small extension in: {folder}",
            "",
            "1. Zed builds the extension itself; Rust must come from rustup.",
            '2. In Zed run the command "zed: install dev extension" and pick the folder above.',
            "3. In Zed's settings.json, add:",
            '     { "lsp": { "turtle-lsp": { "binary": { "path": "'
            + (server or SERVER_PROGRAM)
            + '" } } } }',
            "4. Open the folder with the .ttl files, then open one.",
            "",
            "The extension defines a Turtle language without a grammar, so there is no syntax colouring.",
        ]
    )


def _neovim_steps(server: str | None) -> str:
    return "\n".join(
        [
            _server_line(server),
            "",
            "Neovim 0.10 or later needs no extension. Put this in your configuration:",
            "",
            _NEOVIM_SNIPPET % (server or SERVER_PROGRAM),
            "",
            "Then open a .ttl file.",
        ]
    )


def instructions(editor_id: str, server: str | None, folder: Path) -> str:
    """The steps to set up *editor_id*, naming the *server* program and the *folder* its extension was written to."""
    editor = _BY_ID[editor_id]
    steps = {
        VSCODE: lambda: _vscode_steps(server, folder, editor),
        ZED: lambda: _zed_steps(server, folder),
        NEOVIM: lambda: _neovim_steps(server),
    }
    body = steps[editor.family]()
    return (
        f"{body}\n\nNo project file is needed: {SERVER_PROGRAM} checks any folder, and a turtle-lsp.json in it only "
        "changes the rules.\n\nWhat you get: the findings of turtle-lsp (red and yellow marks with the rule and "
        "message on hover) when a .ttl file is opened and when it is saved: the same ones ster's lint shows, "
        "except the coverage and IRI findings ster adds itself. The server only reports: it cannot stop a save."
    )
