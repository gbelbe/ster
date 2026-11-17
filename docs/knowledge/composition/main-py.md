---
type: Tool
title: __main__
description: 'Entry point of `python -m ster`: it calls `compose.main`, which wires the application and
  starts the command line.'
code:
- ster/__main__.py
relations:
  imports:
  - /composition/compose-py.md
---
# __main__

Entry point of `python -m ster`: it calls `compose.main`, which wires the application and starts the command line.

Imports: [compose](compose-py.md).
