---
type: Tool
title: session_files
description: 'The files a session holds and what each may do (main, editable, read-only): a pure value
  every front-end changes the same way, and remembered in the folder''s ster project.'
code:
- ster/session_files.py
relations:
  imports:
  - /application/edit-target-py.md
  - /application/project-py.md
  - /domain/model-py.md
  - /shared/rdf-files-py.md
---
# session_files

`SessionFiles(main, context, unlocked)` is the one description of a session's files: the main file is always editable, the files beside it are editable (unlocked) or read-only. `unlock` and `lock` each return a new value and touch no file; changes that cannot be made (locking the main file, naming a file that is not open) raise `SessionFilesError` with the reason in words. `rows()` lists each file with its `Role`, in the order front-ends show them.

`remember` and `recalled` keep the choice in `.ster/project.json` (the `context` and `unlocked` maps, relative to the project root), so the same files open the same way next time; files gone from disk are dropped. `file_facts` reads, from the model, what `edit_target` needs to know about each open file (its namespaces, its entities by kind, whether it can be written). `opening(main, context, unlock)` is the rule every entry point shares for which files open editable: the unlock it was given, else what was last unlocked beside `main`, always among the context files. The terminal editor reads and writes it through `tui/remembered_context.py`; the HTTP API is meant to wrap the same functions.

Imports: [edit_target](edit-target-py.md), [project](project-py.md), [model](../domain/model-py.md), [rdf_files](../shared/rdf-files-py.md).
