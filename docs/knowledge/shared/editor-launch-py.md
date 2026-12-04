---
type: Tool
title: editor_launch
description: Hands a folder to a code editor on PATH (VS Code, Cursor, Windsurf, VSCodium or Zed) so the
  person edits the files where turtle-lsp's findings show.
code:
- ster/editor_launch.py
relations:
  imports:
  - /shared/init-py.md
  - /shared/paths-py.md
---
# editor_launch

How ster opens the project folder in a code editor (Explore ▸ "Open folder in editor", e).

`find_editors` returns every one of `CODE_EDITORS` (VS Code's `code`, Cursor's `cursor`, Windsurf's `windsurf`, VSCodium's
`codium`, then Zed's `zed`) whose command is on `PATH`, in that order; the caller asks which when there are several. An editor
installed as a macOS application whose command was never put on `PATH` is not started from inside the application:
`find_installed_editor` finds it there (`APPLICATION_FOLDERS`, under each name the application has had: Cursor's current
release is `Grok Build.app`) and `not_on_path_steps` gives the one command that links it
into a folder of the person's own on `PATH` (else `/usr/local/bin`, with `sudo`), so every program finds it from then on.
`open_folder` starts that command with the folder as its one argument, detached from ster's terminal, and returns at
once; it raises `OSError` when the command cannot start. The editor then shows the files with turtle-lsp's language
server (see [lsp_setup](lsp-setup-py.md)), while ster follows what the editor saves (see the file watch in
[the terminal editor](../driving/tui.md)). The folder is the open file's project folder (`project.home_of`).

Imports: [__init__](init-py.md), [paths](paths-py.md).
