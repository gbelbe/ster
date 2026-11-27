---
type: Tool
title: rdf_files
description: Which files ster reads as RDF, which are SHACL shapes files, and where they sit in a folder.
code:
- ster/rdf_files.py
---
# rdf_files

Which files ster reads as RDF, and the RDF files directly inside one folder.

Ontology files are the RDF files that are not shapes files: a name ending in `.shapes.ttl` holds rules about the
ontology, so it is never offered to open or edit, and `shapes_files_under` finds those files at any depth, skipping
hidden and tooling folders as the ontology search does.
