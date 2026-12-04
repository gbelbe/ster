---
type: Tool
title: editor_extension
description: Finds out whether a VS Code editor has turtle-lsp's extension, and writes, builds and installs
  it when it does not.
code:
- ster/editor_extension.py
relations:
  imports:
  - /shared/init-py.md
  - /shared/lsp-setup-py.md
  - /shared/paths-py.md
---
# editor_extension

VS Code and the editors built on it (Cursor, Windsurf, VSCodium) show turtle-lsp's findings only through an extension, and
the one ster writes (see [lsp_setup](lsp-setup-py.md)) is built with Node.js. This module does what the manual steps of
Settings ▸ "Language server for .ttl files…" say, so that Explore ▸ "Open folder in editor" (e) can offer to do it.

`is_missing` runs `<editor> --list-extensions` and is true only when the editor answered and `local.turtle-lsp-ster` is not in
the list (the other turtle-lsp extension, from the marketplace, does not count: it is not ster's). An editor that cannot say
what it has is not called missing it. `missing_tools` names the Node.js programs (`npm`, `npx`) that are not on `PATH`.
`set_up` writes the extension into the editor's folder under ster's config (`extension_folder`), with the full path of the
bundled turtle-lsp as the default of its `turtleLsp.serverPath` setting, so no setting of the person's is touched; then runs
`npm install`, builds it with `@vscode/vsce`, and installs the `.vsix` with the editor's own command. Each command is a list
run with no shell; `set_up` tells its caller what it is about to do and stops at the first command that fails, returning
why. The caller, [the terminal editor](../driving/tui.md), runs it off the UI thread and opens the folder either way.

Imports: [__init__](init-py.md), [lsp_setup](lsp-setup-py.md), [paths](paths-py.md).
