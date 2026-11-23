---
type: Tool
title: model
description: Pure domain model — no RDF, no IO, no side effects.
code:
- ster/model.py
relations:
  imports:
  - /domain/builtin-uri-py.md
---
# model

Pure domain model — no RDF, no IO, no side effects.

A `Taxonomy` also carries what a multi-file session needs to write each file back: `context_source` (which context file defines an entity), `context_statements` and `context_residue` (what each file contributed), `context_keys` (what a contributed literal is about, so a changed value still finds its file) and `context_baseline` (what each context file owned at load, so a save can tell what changed). `unlocked_files` names the context files the person has unlocked, and `is_locked(uri)` is true for an entity a still-locked file defines: only those are read-only. All are excluded from equality.

Imports: [builtin_uri](builtin-uri-py.md).
