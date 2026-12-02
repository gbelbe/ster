"""Setting up an editor to show the findings of the skai ontology toolkit in .ttl files.

The toolkit's ``lsp`` command is a language server: the editor starts it as a child process, speaks to it on
its standard input and output, and stops it when the editor closes. ster starts nothing. VS Code and Zed do not
run a language server from a setting alone; each needs a small extension. This module holds those extensions as
text, writes them where the person can build them, and writes the steps that go with each editor.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

SERVER_PROGRAM = "skai-ontology-toolkit"
PROJECT_FILE = "ontology.yml"  # the toolkit reads only a folder that holds this file, and says nothing in any other
VSCODE = "vscode"
ZED = "zed"
NEOVIM = "neovim"


@dataclass(frozen=True)
class Editor:
    """An editor the setup is written for."""

    id: str
    label: str


EDITORS = (Editor(VSCODE, "VS Code"), Editor(ZED, "Zed"), Editor(NEOVIM, "Neovim"))

_VSCODE_PACKAGE = """\
{
  "name": "skai-ontology",
  "displayName": "Skai ontology",
  "description": "Shows the findings of skai-ontology-toolkit in .ttl files.",
  "version": "0.0.1",
  "publisher": "local",
  "engines": { "vscode": "^1.80.0" },
  "main": "./extension.js",
  "activationEvents": ["onStartupFinished"],
  "contributes": {
    "languages": [{ "id": "turtle", "aliases": ["Turtle"], "extensions": [".ttl"] }],
    "configuration": {
      "title": "Skai ontology",
      "properties": {
        "skai.serverPath": {
          "type": "string",
          "default": "skai-ontology-toolkit",
          "description": "The skai-ontology-toolkit program. Use the full path when VS Code does not find it on PATH."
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
  const command = vscode.workspace.getConfiguration("skai").get("serverPath");
  client = new LanguageClient(
    "skai",
    "Skai ontology",
    { command, args: ["lsp"] },
    { documentSelector: [{ scheme: "file", pattern: "**/*.ttl" }] }
  );
  return client.start();
};

exports.deactivate = function deactivate() {
  return client ? client.stop() : undefined;
};
"""

_ZED_MANIFEST = """\
id = "skai-ontology"
name = "Skai ontology"
description = "Shows the findings of skai-ontology-toolkit in .ttl files."
version = "0.0.1"
schema_version = 1
authors = ["local"]
repository = "https://example.invalid/skai-ontology-zed"

[language_servers.skai]
name = "Skai ontology toolkit"
languages = ["Turtle"]
"""

_ZED_LANGUAGE = """\
name = "Turtle"
path_suffixes = ["ttl"]
line_comments = ["# "]
"""

_ZED_CARGO = """\
[package]
name = "skai-ontology-zed"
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

struct SkaiOntology;

impl zed::Extension for SkaiOntology {
    fn new() -> Self {
        SkaiOntology
    }

    fn language_server_command(
        &mut self,
        _id: &LanguageServerId,
        worktree: &zed::Worktree,
    ) -> Result<zed::Command> {
        // A path set in Zed's settings wins: lsp > skai > binary > path.
        let configured = LspSettings::for_worktree("skai", worktree)
            .ok()
            .and_then(|settings| settings.binary)
            .and_then(|binary| binary.path);
        let command = match configured {
            Some(path) => path,
            None => worktree.which("skai-ontology-toolkit").ok_or_else(|| {
                "skai-ontology-toolkit was not found on PATH; set lsp.skai.binary.path in Zed's settings"
                    .to_string()
            })?,
        };
        Ok(zed::Command {
            command,
            args: vec!["lsp".to_string()],
            env: Default::default(),
        })
    }
}

zed::register_extension!(SkaiOntology);
"""

_EXTENSIONS: dict[str, dict[str, str]] = {
    VSCODE: {"package.json": _VSCODE_PACKAGE, "extension.js": _VSCODE_EXTENSION},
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
    local root = vim.fs.root(args.buf, "ontology.yml")
    if root then
      vim.lsp.start({ name = "skai", cmd = { "%s", "lsp" }, root_dir = root })
    end
  end,
})"""

_NO_SERVER = (
    f"{SERVER_PROGRAM} was not found on PATH. It is installed separately from ster: install it, then open this "
    "window again so the steps below carry its path."
)


def project_file_text(name: str) -> str:
    """A project file that has the toolkit check every ``.ttl`` file under the folder; *name* is the project's."""
    return (
        "version: 1\n"
        "project:\n"
        f"  name: {json.dumps(name)}\n"  # a JSON string is a valid YAML one, whatever the folder is called
        "sources:\n"
        "  turtle:\n"
        "    - '**/*.ttl'\n"
    )


def has_project_file(folder: Path) -> bool:
    """True when *folder* holds the toolkit's project file."""
    return (folder / PROJECT_FILE).is_file()


def write_project_file(folder: Path) -> Path:
    """Write the project file into *folder*, named after it, and return its path."""
    target = folder / PROJECT_FILE
    target.write_text(project_file_text(folder.name), encoding="utf-8")
    return target


def find_server() -> str | None:
    """Where the toolkit program is, when it is on PATH."""
    return shutil.which(SERVER_PROGRAM)


def extension_files(editor_id: str) -> dict[str, str]:
    """The files of the extension an editor needs, by path inside its folder; none for an editor that needs none."""
    return dict(_EXTENSIONS.get(editor_id, {}))


def write_extension(editor_id: str, folder: Path) -> list[Path]:
    """Write the extension of *editor_id* into *folder* and return the files written."""
    written = []
    for relative, text in extension_files(editor_id).items():
        target = folder / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        written.append(target)
    return written


def _server_line(server: str | None) -> str:
    return f"The server: {server}" if server else _NO_SERVER


def _vscode_steps(server: str | None, folder: Path) -> str:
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
            f"     code --install-extension {folder}/skai-ontology-0.0.1.vsix",
            '3. In VS Code settings, set "skai.serverPath" to:',
            f"     {server or SERVER_PROGRAM}",
            "   (VS Code started from the Dock does not see your shell's PATH, so give the full path.)",
            "4. Open the folder that holds ontology.yml, then open a .ttl file.",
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
            '     { "lsp": { "skai": { "binary": { "path": "'
            + (server or SERVER_PROGRAM)
            + '" } } } }',
            "4. Open the folder that holds ontology.yml, then open a .ttl file.",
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
            "Then open a .ttl file inside a folder that holds ontology.yml.",
        ]
    )


def instructions(editor_id: str, server: str | None, folder: Path) -> str:
    """The steps to set up *editor_id*, naming the *server* program and the *folder* its extension was written to."""
    steps = {
        VSCODE: lambda: _vscode_steps(server, folder),
        ZED: lambda: _zed_steps(server, folder),
        NEOVIM: lambda: _neovim_steps(server),
    }
    body = steps[editor_id]()
    return (
        f"{body}\n\nThe toolkit reads only a folder that holds {PROJECT_FILE}, and shows nothing in any other. "
        f"Pressing e in ster offers to create it for the folder of the open file.\n\nWhat you get: the findings of the toolkit (red and yellow marks with the rule and message on "
        "hover) when a .ttl file is opened and when it is saved. The server only reports: it cannot stop a save."
    )
