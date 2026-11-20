---
type: Tool
title: desktop_app
description: 'The desktop app as one program: the window, and the terminal UI and page server it starts
  as children of itself.'
code:
- ster/desktop_app.py
relations:
  imports:
  - /composition/compose-py.md
  - /driven/host-link-py.md
  - /driven/server-settings-py.md
  - /driving/desktop.md
  - /driving/tui.md
  - /shared/init-py.md
---
# desktop_app

The desktop app as one program: the window, and the terminal UI and page server it starts as children of itself.

A built app is a single executable, so a child is this same program started with a flag: `--tui` runs the terminal UI (wired like `ster`), `--serve-tui` serves it to a page (textual-serve), `--smoke` shows a window that only looks (the built app's check in CI). With no flag it opens the native window on the home folder. The terminal UI is told, through `STER_SERVER_PORT`, to serve its graph viewer on a port of its own. Run from source (`python -m ster.desktop_app`) it starts itself under Python, so the path a built app takes is the path the tests take. It lives in the composition layer because it names the adapters and the commands, which no front-end may. `packaging/` builds it with PyInstaller.

Imports: [compose](compose-py.md), [host_link](../driven/host-link-py.md), [server_settings](../driven/server-settings-py.md), [desktop](../driving/desktop.md), [tui](../driving/tui.md), [__init__](../shared/init-py.md).
