"""The knowledge check lists the code files that need a page: not caches, and not the program a build fetches."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]


def _load():  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(
        "check_knowledge", ROOT / "scripts" / "check_knowledge.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["check_knowledge"] = module
    spec.loader.exec_module(module)
    return module


def test_the_fetched_program_and_caches_are_not_code_to_describe(tmp_path: Path) -> None:
    check = _load()
    for name in ("pkg/a.py", "pkg/__pycache__/a.pyc", "pkg/_bin/turtle-lsp", "pkg/sub/b.py"):
        file = tmp_path / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("x")
    layout = SimpleNamespace(covered=["pkg"])
    assert check.covered_files(tmp_path, layout) == ["pkg/a.py", "pkg/sub/b.py"]
