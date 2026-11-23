---
type: Tool
title: session
description: 'What can be done to a session''s files and in what order: lock, unlock and place a new entity,
  with the effects injected so the editor and the API share the steps.'
code:
- ster/session.py
relations:
  imports:
  - /application/edit-target-py.md
  - /application/session-files-py.md
  - /domain/model-py.md
---
# session

The operations on a session's files that every front-end performs the same way. `change_lock(files, path, locked=..., flush=..., apply=...)` checks the change first (a refusal changes nothing), flushes pending edits, applies the new roles, then remembers the choice. `place_new(taxonomy, files, uri, last_edited)` asks `edit_target` where a new entity is saved (with nothing beside the main file editable it answers the main file without reading anything), and `record_placement` writes that into the taxonomy. `apply_roles` makes the taxonomy agree with the files about what may be edited.

The terminal editor supplies the effects (repainting, asking "Save it to…"); the HTTP API is meant to supply its own.

Imports: [edit_target](edit-target-py.md), [session_files](session-files-py.md), [model](../domain/model-py.md).
