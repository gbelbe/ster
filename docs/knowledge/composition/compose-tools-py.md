---
type: Tool
title: compose_tools
description: The housekeeping the menus offer on the open file (save a copy, clear saved graphs, create
  the CI workflow), built from the command line's own code.
code:
- ster/compose_tools.py
relations:
  imports:
  - /driven/store.md
  - /driving/init-ci-py.md
  - /shared/init-py.md
---
# compose_tools

The adapter for the `ProjectTools` port: saving a copy is `ster convert`, clearing is `ster cache clear`, the CI workflow is `ster init-ci`. It lives in the composition root because it reaches the store and the project scaffolder, which the terminal editor may not import. The editor reads it through `ster/tui/project_tools.py`.

Imports: [store](../driven/store.md), [init_ci](../driving/init-ci-py.md), [__init__](../shared/init-py.md).
