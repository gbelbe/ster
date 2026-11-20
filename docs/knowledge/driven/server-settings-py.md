---
type: Tool
title: server_settings
description: 'Where the ster server''s settings live: its address, the graph-viewer thresholds and the
  API token.'
code:
- ster/server_settings.py
relations:
  imports:
  - /shared/init-py.md
  - /shared/paths-py.md
---
# server_settings

Where the ster server's settings live: its address, the graph-viewer thresholds and the API token.

`STER_SERVER_URL` and `STER_SERVER_PORT` in the environment win over the saved address (a program that starts ster as a part of itself, the desktop app, uses them to give its server a port of its own); a value that is not a port number is ignored.

Imports: [__init__](../shared/init-py.md), [paths](../shared/paths-py.md).
