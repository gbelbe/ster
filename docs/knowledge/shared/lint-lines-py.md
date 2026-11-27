---
type: Tool
title: lint_lines
description: The ids of the lint report lines that speak about SHACL shapes, shared by the lint and the
  screens that show it.
code:
- ster/lint_lines.py
---
# lint_lines

The ids of the lint report lines that speak about SHACL shapes, shared by the lint and the screens that show it.

The lint adds one line per shape of the project's shapes files: `SHAPE000` says how many entities it applies to (information),
`SHAPE001` warns that it applies to none. The lint panel's "Shapes" section shows both; the counts of problems keep only the warning.
