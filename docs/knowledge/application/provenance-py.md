---
type: Tool
title: provenance
description: Which file a statement in the session graph came from.
code:
- ster/provenance.py
relations:
  imports:
  - /domain/model-py.md
---
# provenance

Which file a statement in the session graph came from.

A statement is placed by the exact triple a context file contributed, by what it is about (same subject, predicate and language or datatype as a contributed literal, so a changed label stays with the file that supplied it), by the file that defines its subject, and otherwise by the editable file. `partition(taxonomy, triples)` sorts a graph by file; it is what a save that writes several files will use.

Imports: [model](../domain/model-py.md).
