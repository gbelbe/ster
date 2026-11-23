---
type: Package
title: core
description: Application core for ster — the shared command pipeline every front-end calls.
code:
- ster/core
relations:
  imports:
  - /domain/domain.md
  - /domain/exceptions-py.md
  - /domain/handles-py.md
  - /domain/model-py.md
  - /domain/operations-py.md
  - /domain/validator-py.md
  - /domain/workspace-py.md
---
# core

Application core for ster — the shared command pipeline every front-end calls.

Every command that commits keeps the model it replaced (`history.py`: a bounded stack of steps, 50 for an ordinary model and 10 for a large one). `TaxonomyService.undo` and `redo` put such a model back as a change of their own: saved, version bumped, rename listeners told the other way. They keep the live session's roles and file baselines rather than the snapshot's, so a restored model is written correctly to every file it touches, and they refuse a change in a file that is read-only now. The history is forgotten by `clear_history` when a file changes under the session.

Imports: [domain](../domain/domain.md), [exceptions](../domain/exceptions-py.md), [handles](../domain/handles-py.md), [model](../domain/model-py.md), [operations](../domain/operations-py.md), [validator](../domain/validator-py.md), [workspace](../domain/workspace-py.md).
