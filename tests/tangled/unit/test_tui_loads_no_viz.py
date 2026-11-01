"""A clean process that imports the editor loads no viz module and no web stack.

The editor reaches views through ports; this is the import-time proof, in a process of its own so nothing a
neighbouring test imported can hide a dependency.
"""

from __future__ import annotations

import json
import subprocess
import sys

CODE = """
import json, sys
import ster.nav.logic, ster.tui.app, ster.tui.query_screen
web = {"fastapi", "starlette", "uvicorn"}
viz = ("ster.viz", "ster.view_", "ster.api", "ster.mcp", "ster.graph_http", "ster.graph_api")
loaded = sorted(m for m in sys.modules if m.split(".")[0] in web or m.startswith(viz))
print(json.dumps(loaded))
"""


def test_importing_the_editor_loads_no_viz_module_and_no_web_stack() -> None:
    done = subprocess.run(
        [sys.executable, "-I", "-c", CODE], capture_output=True, text=True, check=False
    )

    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == []
