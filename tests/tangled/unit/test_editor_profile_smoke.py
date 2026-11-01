"""The editor profile: the terminal editor runs, edits and saves with no web stack and no viz tool.

This is the first profile smoke of the target architecture: the editor core, the file repository and the TUI, in a
process where importing FastAPI, Starlette, Uvicorn or any viz or MCP module fails. It runs the real app headless,
opens a file through the repository, renames a concept, saves it through the repository and reads it back.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

CODE = '''
import asyncio, importlib.abc, json, pathlib, sys, tempfile

WEB = {"fastapi", "starlette", "uvicorn"}
VIZ = ("ster.viz_", "ster.view_links", "ster.api", "ster.mcp", "ster.graph_http", "ster.graph_api")


class Blocker(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path, target=None):
        if name.split(".")[0] in WEB or name.startswith(VIZ):
            raise ImportError("not part of the editor profile: " + name)
        return None


sys.meta_path.insert(0, Blocker())

from ster.store.repository import FileRepository
from ster.tui import repository
from ster.tui.app import OntologyApp

TTL = """@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix ex: <https://example.org/t#> .
ex:Scheme a skos:ConceptScheme ; skos:prefLabel "Camping"@en .
ex:Tent a skos:Concept ; skos:prefLabel "Tent"@en ; skos:inScheme ex:Scheme ; skos:topConceptOf ex:Scheme .
"""
TENT = "https://example.org/t#Tent"


async def main():
    path = pathlib.Path(tempfile.mkdtemp()) / "o.ttl"
    path.write_text(TTL, encoding="utf-8")
    repository.install(FileRepository())
    app = OntologyApp(repository.current().load(path), source="o.ttl", path=path)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        offered = [app.check_action(action, ()) for action in ("open_map", "open_timeline")]
        app.tax.concepts[TENT].labels[0].value = "Marquee"
        app._save_dirty = True
        app._flush_save()
    saved = repository.current().load(path).concepts[TENT].labels[0].value
    loaded = sorted(m for m in sys.modules if m.split(".")[0] in WEB or m.startswith(VIZ))
    print(json.dumps({"offered": offered, "saved": saved, "loaded": loaded}))


asyncio.run(main())
'''


def test_the_editor_runs_edits_and_saves_without_the_web_stack_or_a_viz_tool() -> None:
    done = subprocess.run(
        [sys.executable, "-I", "-c", CODE],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "STER_NO_CACHE": "1"},
    )

    assert done.returncode == 0, done.stderr
    report = json.loads(done.stdout.strip().splitlines()[-1])
    assert report == {"offered": [False, False], "saved": "Marquee", "loaded": []}
