---
type: Tool
title: serve_target
description: 'What ``ster serve`` serves: a file, or a SPARQL endpoint kept live.'
code:
- ster/serve_target.py
relations:
  imports:
  - /domain/model-py.md
  - /driven/api-server-py.md
  - /driven/endpoint-probe-py.md
  - /driven/live-source-py.md
  - /driven/sparql-endpoint-py.md
  - /driven/store.md
  - /driven/viz-vowl.md
---
# serve_target

What ``ster serve`` serves: a file, or a SPARQL endpoint kept live.

A file target carries the context files beside it and which of them are unlocked (`unlock`), so the server loads the same files the editor does: `ster serve --unlock FILE` (or what the editor last unlocked beside the same file, by `session_files.opening`) makes those context files editable, and a save writes them.

Imports: [model](../domain/model-py.md), [api_server](../driven/api-server-py.md), [endpoint_probe](../driven/endpoint-probe-py.md), [live_source](../driven/live-source-py.md), [sparql_endpoint](../driven/sparql-endpoint-py.md), [store](../driven/store.md), [viz_vowl](../driven/viz-vowl.md).
