---
type: Package
title: desktop
description: 'The desktop app: ster in a window of its own, with the views it opens as tabs.'
code:
- ster/desktop
---
# desktop

The desktop app: ster in a window of its own, with the views it opens as tabs.

A front-end like the terminal editor and the command line. `tabs` is the pure model of the window's tabs: the first tab holds ster and stays, and each view ster opens gets a tab named by the label it was opened with. `shell` answers the window's requests without a socket: the page, the tab list, a posted link (only web addresses, only under the launcher's secret address), a click on a tab, a close. `serve` puts it on a local port. The page (`assets/shell.html`) only draws the tabs the model holds. `launcher` is the use case: it serves the page, starts the terminal UI as a child process (`tui_process`, which runs `tui_server`, textual-serve with the browser's right-click menu off) with two environment variables (the page's link address, and a free port for the terminal UI's own viewer server, so the app never joins another `ster` that already holds the saved port on the machine), shows a `Window`, and stops both when the window closes. `window` is the native window (pywebview, the only module that imports it, loaded only when a window opens); `AddressOnly` stands in for it with `ster desktop --no-window`. `smoke` is the window the built app's check uses: it loads every view and screen, fetches the page and the terminal UI, and says so or raises. Only the composition root (`compose`, `desktop_app`) imports this package: it registers `ster desktop` and names the terminal UI's command and the environment variables, because a front-end may not import the adapters or its siblings.
