---
type: Tool
title: host_link
description: 'The desktop window as a ``LinkOpener``: a link is handed to it and becomes a tab.'
code:
- ster/host_link.py
---
# host_link

The desktop window as a ``LinkOpener``: a link is handed to it and becomes a tab.

The terminal UI runs in a process the desktop launcher starts, so it cannot call the window. The launcher gives it the address of a small local endpoint (`STER_OPEN_URL`) and this adapter posts each link there, with its label. `compose` installs it in place of the system browser when that address is set and is a local http address; a window that refuses the link or does not answer makes `open` answer False. Its messages say the view opened in a tab (and leave the address out, which means nothing to someone using the window).
