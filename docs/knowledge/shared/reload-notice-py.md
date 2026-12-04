---
type: Tool
title: reload_notice
description: The script every ster web page carries to say that ster reloaded the ontology after another
  program changed a file.
code:
- ster/reload_notice.py
---
# reload_notice

When another program saves a file ster has open, the terminal editor reloads it (`tui/app/_file_watch.py`) and pushes the new
model to the running server together with the names of the changed files. The server's event stream (`/api/events`) carries them
as `{"type": "updated", "changed": ["onto.ttl"]}`; ster's own edits send the same event with no `changed`, and no page shows
anything for them.

This module puts one small script (`assets/reload_notice.js`) into a page: `with_notice(page, token, live=...)` adds it before
`</body>`, and `script_tag` is the same block alone. It listens to the event stream with the page's token and shows a notice
when the event names files.

- `live=True` is for the graph page (`viz_vowl`), which redraws itself on every event: the notice says the view is up to date and
  goes away by itself.
- `live=False` is for the pages of the viz tools (map, timeline, charts, graph by query), served by `graph_http.page_host`: they
  keep what they drew, so the notice says so and offers "Reload view".
- A page inside another page (the agent chat embeds map, graph and timeline in frames) stays silent, because every listening page
  holds one connection and a browser gives a server only a few. The chat page has its own notice, fed by the agent app's
  `/ster-events` route, which opens the stream with ster's token.
- A page without a token (the static export) is returned unchanged.
