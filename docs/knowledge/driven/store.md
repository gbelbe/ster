---
type: Package
title: store
description: Public surface of ster.store, now split across submodules.
code:
- ster/store
relations:
  imports:
  - /application/diagnosis-py.md
  - /application/provenance-py.md
  - /domain/domain.md
  - /domain/handles-py.md
  - /domain/model-py.md
  - /domain/workspace-ops-py.md
  - /shared/init-py.md
  - /shared/paths-py.md
  - /shared/version-py.md
---
# store

Public surface of ster.store, now split across submodules.

`save(taxonomy, path)` writes the editable file and also every context file the edits changed. At load, each context file's ground triples (as the merged model serialises them) are kept in `Taxonomy.context_baseline`; at save, the difference from that baseline is applied to the file as it is on disk, so only what changed is touched and anything ster does not model stays. A statement is placed by `ster.provenance` (exact triple, or the same subject, predicate and language). Every file is staged to a synced temp file first and only then moved into place, so a failure before the moves leaves all of them as they were; a file nothing touched is not rewritten. `save(taxonomy, <a context file>)` writes that file alone. Only files named in `load(..., unlock=[...])` are ever written: a context file left locked is read-only (its entities are refused an edit and a save never touches it).

Imports: [diagnosis](../application/diagnosis-py.md), [provenance](../application/provenance-py.md), [domain](../domain/domain.md), [handles](../domain/handles-py.md), [model](../domain/model-py.md), [workspace_ops](../domain/workspace-ops-py.md), [__init__](../shared/init-py.md), [paths](../shared/paths-py.md), [_version](../shared/version-py.md).
