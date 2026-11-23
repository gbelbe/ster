---
type: Tool
title: edit_target
description: 'Which open file an edit belongs in: a pure decision from facts (the defining file, a namespace
  match, the file edited last) that answers with a file, a short list to choose from, or a refusal.'
code:
- ster/edit_target.py
---
# edit_target

`choose_target(intent, files, owner_of, last_edited)` decides where an edit is written when a session holds several files. Editing or adding under an existing entity follows the file that defines it (refused, naming the file, when that file is read-only). A new entity goes to the writable file whose namespace its URI belongs to (longest match), else the file already holding most entities of that kind; a tie goes to the file edited last, otherwise the tied files are offered. Nothing here touches a file. The terminal editor asks it where a new entity is saved (`tui/app/_placement.py`, with `session_files.file_facts` supplying the facts); the HTTP API is meant to ask it too.
