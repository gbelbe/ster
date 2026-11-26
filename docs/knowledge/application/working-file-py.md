---
type: Tool
title: working_file
description: Opening a session's files in the only safe order, flushing the pending edit, loading, then
  applying.
code:
- ster/working_file.py
---
# working_file

Opening a session's files in the only safe order: flush the pending edit, load the new files, then apply them. The side effects are injected, so the order is testable without a screen.
