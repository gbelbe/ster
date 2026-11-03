"""Where a test file may live.

Tests were moved out of ``tests/unit``, ``tests/step_defs``, ``tests/characterization`` and the top of
``tests/`` into bricks (``tests/<brick>/``, each with a conftest of its own); ``tests/tangled/`` held what could not stand
alone and is gone.
A branch cut before the move that adds a test the old way is merged by git into a folder that no
longer exists, with no conflict; this test is what catches it.
"""

from pathlib import Path

TESTS = Path(__file__).resolve().parents[1]
LEGACY_FOLDERS = ("unit", "step_defs", "characterization")
HOME_RULE = "put it in the brick it tests (tests/<brick>/, with its own conftest)"


def python_files(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.rglob("*.py") if "__pycache__" not in p.parts)


def test_no_test_file_is_left_in_a_folder_that_was_emptied():
    found = {name: python_files(TESTS / name) for name in LEGACY_FOLDERS if (TESTS / name).is_dir()}
    assert {name: files for name, files in found.items() if files} == {}, HOME_RULE


def test_no_test_file_sits_at_the_top_of_tests():
    top = sorted(p.name for p in TESTS.glob("test_*.py"))
    assert top == [], HOME_RULE


def test_the_tangled_folder_is_gone():
    assert not (TESTS / "tangled").exists(), HOME_RULE
