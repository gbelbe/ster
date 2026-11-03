"""The query trace library is portable: it has its own command and imports nothing else of ster."""

from __future__ import annotations

import ast
from pathlib import Path

import ster.query_trace

LIBRARY = Path(ster.query_trace.__file__).parent
LIBRARY_MODULES = 5  # the library has more modules than this, so an empty scan cannot pass


def _ster_imports(path: Path) -> list[str]:
    found: list[str] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.append(node.module)
        elif isinstance(node, ast.ImportFrom) and node.level > 1:
            found.append("." * node.level + (node.module or ""))
        elif isinstance(node, ast.Import):
            found.extend(alias.name for alias in node.names)
    return [m for m in found if m == "ster" or m.startswith(("ster.", ".."))]


def test_the_library_has_modules_to_check() -> None:
    assert len(list(LIBRARY.glob("*.py"))) > LIBRARY_MODULES


def test_no_module_of_the_library_imports_the_rest_of_ster() -> None:
    offenders = {
        path.name: imports for path in LIBRARY.rglob("*.py") if (imports := _ster_imports(path))
    }

    assert offenders == {}


def test_the_check_sees_an_import_of_ster(tmp_path: Path) -> None:
    sample = tmp_path / "leaky.py"
    sample.write_text(
        "from ster import model\nfrom .. import store\nimport json\n", encoding="utf-8"
    )

    assert _ster_imports(sample) == ["ster", ".."]
