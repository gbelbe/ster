---
type: Package
title: vendored
description: The third-party browser libraries the graph, timeline and map pages need, shipped as files
  so a first run downloads nothing.
code:
- ster/vendored
---
# vendored

The third-party browser libraries (d3, the Cytoscape layout plugins, vis-timeline, Leaflet) the graph, timeline and map pages inline, kept as files in `assets/` with their version and SHA-512 in `assets/vendored.json`.

The files are third-party bytes: never reformat them or let a hook change them, because their hash is checked against that manifest and against `package.json`. `ster.viz_shared.bundled_text` reads them; only an install without them falls back to downloading from a CDN.
