---
type: Tool
title: file_stamps
description: Which watched files another program changed, by size and time first and content only when
  those moved.
code:
- ster/file_stamps.py
---
# file_stamps

Which watched files were changed by someone else since ster last looked.

`FileStamps` remembers, for each file, its modification time, size and a digest of its content. `changed()` compares
the size and time first (one `stat` per file) and reads the content only when those moved, so a file that was touched
but not changed is not reported and watching a large file that did not move costs nothing. `accept()` takes what the
files hold now as known: ster calls it after it wrote its own files and after it read a changed one, so neither is
reported again. A deleted file is a change.
