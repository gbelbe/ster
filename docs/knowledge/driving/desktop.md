---
type: Package
title: desktop
description: 'The desktop app: ster in a window of its own, with the views it opens as tabs.'
code:
- ster/desktop
---
# desktop

The desktop app: ster in a window of its own, with the views it opens as tabs.

A front-end like the terminal editor and the command line. `tabs` is the pure model of the window's tabs: the first tab holds ster and stays, and each view ster opens gets a tab named by the label it was opened with. `shell` answers the window's requests without a socket: the page, the tab list, a posted link (only web addresses, only under the launcher's secret address), a click on a tab, a close. `serve` puts it on a local port. The page (`assets/shell.html`) only draws the tabs the model holds. The window itself and the process that serves the terminal UI come in later modules.
