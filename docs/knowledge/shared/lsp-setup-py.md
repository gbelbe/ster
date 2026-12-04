---
type: Tool
title: lsp_setup
description: The editor extensions and the steps that make an editor show turtle-lsp's findings in .ttl
  files.
code:
- ster/lsp_setup.py
---
# lsp_setup

How an editor is set up to show the findings of turtle-lsp in `.ttl` files.

`turtle-lsp`, run with no argument, is a language server: the editor starts it as a child process and speaks to it on
standard input and output, so ster starts nothing. The program is the one the ster wheel carries (the TUI hands its path
to `instructions`, from the lint port's `server_program`), and it needs no project file: it checks any folder, and a
`turtle-lsp.json` there only changes its rules. VS Code and Zed cannot run a language server from a setting alone and
each needs a small extension; Neovim needs only a snippet. Cursor, Windsurf and VSCodium are VS Code forks: each is an
`Editor` of the `vscode` family, so it shares VS Code's extension and steps and differs only in its name and the command
that installs the extension (`cursor --install-extension`). This module holds the two extensions as text
(`extension_files`), writes one into a folder (`write_extension`) and writes the steps for an editor (`instructions`),
naming the server's full path because an editor started from the Dock does not see the shell's `PATH`. Given the server's path, `extension_files` and `write_extension` put it in the VS Code extension as the default of `turtleLsp.serverPath`, so a setting is not needed ([editor_extension](editor-extension-py.md) uses this to install the extension by itself). The VS Code
extension starts when VS Code does (`onStartupFinished`), so it does not wait for a workspace of a certain kind.
