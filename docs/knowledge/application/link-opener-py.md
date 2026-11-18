---
type: Tool
title: link_opener
description: 'Where a link goes when ster opens one: a port, so a front-end never names a browser.'
code:
- ster/link_opener.py
---
# link_opener

Where a link goes when ster opens one: a port, so a front-end never names a browser.

The terminal editor, the command line, the web layer and the viz tools ask `current()` for an opener and call `open(url, label)`; the label ("Map", "Timeline", "Agent", "Graph") names the link for a host window with tabs and is ignored by a browser. The composition root chooses the answer with `install()`: today the system browser (`browser`). Until something is installed `open` answers False, which callers report as they do on a machine with no browser.
