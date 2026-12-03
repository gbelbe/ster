"""The turtle-lsp plugin: all of ster's use of the ``turtle-lsp`` program lives here.

turtle-lsp is a separate program (a Rust binary), not a Python library: ster runs its ``check`` command and reads the
JSON it prints. This package turns that report into the plain issue dicts the rest of ster already understands
(``{"severity", "check_id", "message", "subject"}``), so the TUI, the commit check and the fixes never learn how the
findings were made.
"""

from __future__ import annotations

PLUGIN_ID = "turtle_lsp"
