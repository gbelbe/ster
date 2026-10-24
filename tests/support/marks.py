"""Which pytest marks a test module carries at module level, found by file name wherever it sits under tests/.

Read from the source, not by importing the module, and by name, not by path: a test that checks a module is
marked must not break (or pass for the wrong file) when the module moves into a folder.
"""

from __future__ import annotations

import ast
from pathlib import Path

TESTS = Path(__file__).resolve().parents[1]


def _marks_of(path: Path) -> set[str]:
    marks: set[str] = set()
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "pytestmark" for target in node.targets
        ):
            marks |= {
                part.attr
                for part in ast.walk(node.value)
                if isinstance(part, ast.Attribute) and isinstance(part.value, ast.Attribute)
            }
    return marks


def module_marks(file_name: str) -> set[str]:
    """The marks every test module called *file_name* under tests/ carries (a unit test and its step
    definitions may share a name; a mark counts only if all of them have it)."""
    found = [_marks_of(path) for path in TESTS.rglob(file_name)]
    assert found, f"no test module called {file_name}"
    return set.intersection(*found)
