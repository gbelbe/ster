"""scripts/import_footprint.py select: the tests a change can affect, from the import graph."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from tests.support.scripts import load_script

footprint = load_script("import_footprint")

A, M, D = "A", "M", "D"
BRICK_A = "tests/brick/test_a.py"
BRICK_C = "tests/brick/test_c.py"
BRICK_STEPS = "tests/brick/test_steps.py"
BRICK_DOCS = "tests/brick/test_docs.py"
BRICK_FILE = "tests/brick/test_new.py"
BRICK_SCRIPTS = "tests/brick/test_scripts.py"
ASSET = "ster/pkg/assets/app.js"
PKG_TEST = "tests/other/test_pkg.py"
OTHER = "tests/other/test_d.py"
LAYOUT_TEST = "tests/layout/test_layout.py"
SUPPORT_HELPER = "tests/support/helper.py"
PYPROJECT = "pyproject.toml"
ROOT_CONFTEST = "tests/conftest.py"
BRICK_CONFTEST = "tests/brick/conftest.py"
STEPS_FEATURE = "tests/features/ci/build.feature"
NOTE = "docs/note.md"
EVERY_TEST = sorted(
    [BRICK_A, BRICK_C, BRICK_STEPS, BRICK_DOCS, BRICK_SCRIPTS, OTHER, PKG_TEST, LAYOUT_TEST]
)
BRICK_TESTS = sorted([BRICK_A, BRICK_C, BRICK_STEPS, BRICK_DOCS, BRICK_SCRIPTS])
PROJECT = {
    "ster/__init__.py": "",
    "ster/a.py": "from . import b\n",
    "ster/b.py": "",
    "ster/c.py": "",
    "ster/d.py": "",
    "ster/e.py": "",
    "ster/static/app.js": "",
    "ster/pkg/__init__.py": "",
    "ster/pkg/page.py": "",
    ASSET: "",
    "scripts/alpha.py": "",
    "scripts/beta.py": "import alpha\n",
    "scripts/gamma.py": "",
    "tests/__init__.py": "",
    ROOT_CONFTEST: "",
    "tests/brick/__init__.py": "",
    BRICK_CONFTEST: "from ster import c\n",
    BRICK_A: "from ster import a\n",
    BRICK_C: "from tests.support import helper\n",
    BRICK_STEPS: 'scenarios("../features/ci")\n',
    BRICK_DOCS: 'NOTE = "docs/note.md"\n',
    BRICK_SCRIPTS: 'load_script("beta")\n',
    PKG_TEST: "from ster.pkg import page\n",
    "tests/other/__init__.py": "",
    OTHER: "from ster import d  # the importlinter contract names it\n",
    PYPROJECT: '[tool.importlinter]\nroot_package = "ster"\n[tool.pytest]\nx = 1\n',
    "tests/layout/__init__.py": "",
    LAYOUT_TEST: "",
    "tests/support/__init__.py": "",
    SUPPORT_HELPER: "from ster import e\n",
    STEPS_FEATURE: "",
    "tests/features/ops/deploy.feature": "",
    NOTE: "",
    "docs/other.md": "",
}


@pytest.fixture
def tree(tmp_path: Path):
    for name, text in PROJECT.items():
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    return footprint.Tree.load(tmp_path)


def chosen(tree, *changes: tuple[str, str]):
    return footprint.select(list(changes), tree)


def test_a_rename_is_a_deletion_and_an_addition_and_a_copy_is_an_addition() -> None:
    changes = footprint.parse_changes(
        "M\tster/a.py\nR087\tster/b.py\tster/bb.py\nC100\tster/c.py\tster/cc.py\nD\tster/d.py\n", ""
    )

    assert changes == [
        (M, "ster/a.py"),
        (D, "ster/b.py"),
        (A, "ster/bb.py"),
        (A, "ster/cc.py"),
        (D, "ster/d.py"),
    ]


def test_an_untracked_file_is_an_addition_and_nothing_is_no_change() -> None:
    assert footprint.parse_changes("", "ster/new.py\nnotes.txt\n") == [
        (A, "ster/new.py"),
        (A, "notes.txt"),
    ]
    assert footprint.parse_changes("", "") == []


def test_every_conftest_above_a_test_is_loaded_with_it(tree) -> None:
    graph = footprint.build_graph(tree.known)

    assert footprint.conftests_above("tests.brick.test_a", graph) == [
        "tests.brick.conftest",
        "tests.conftest",
    ]
    assert footprint.conftests_above("tests.other.test_d", graph) == ["tests.conftest"]


def test_a_feature_is_named_by_its_file_or_by_its_folder() -> None:
    assert footprint.feature_needles(STEPS_FEATURE) == {
        "build.feature",
        "ci/build.feature",
        "features/ci",
    }


def test_a_module_selects_the_tests_that_import_it_and_what_it_imports_selects_them_too(
    tree,
) -> None:
    assert chosen(tree, (M, "ster/a.py")) == [BRICK_A]
    assert chosen(tree, (M, "ster/b.py")) == [BRICK_A]  # a imports b


def test_a_new_module_nothing_imports_yet_selects_nothing(tree) -> None:
    assert chosen(tree, (A, "ster/new.py")) == []


def test_what_a_brick_conftest_imports_selects_every_test_below_it(tree) -> None:
    assert chosen(tree, (M, "ster/c.py")) == BRICK_TESTS


def test_the_package_init_selects_every_test_that_imports_ster(tree) -> None:
    assert chosen(tree, (M, "ster/__init__.py")) == sorted(set(EVERY_TEST) - {LAYOUT_TEST})


def test_a_deleted_module_selects_the_tests_that_load_a_module_still_writing_its_name(tree) -> None:
    assert chosen(tree, (D, "ster/b.py")) == [BRICK_A]


def test_a_deleted_module_nothing_writes_selects_nothing(tree) -> None:
    assert chosen(tree, (D, "ster/unused.py")) == []


def test_a_test_file_selects_itself(tree) -> None:
    assert chosen(tree, (M, BRICK_A)) == [BRICK_A]


def test_a_new_test_file_also_selects_the_layout_guard(tree, tmp_path: Path) -> None:
    (tmp_path / BRICK_FILE).write_text("")
    grown = footprint.Tree.load(tmp_path)

    assert chosen(grown, (A, BRICK_FILE)) == sorted([BRICK_FILE, LAYOUT_TEST])


def test_a_deleted_test_file_selects_the_layout_guard_alone(tree, tmp_path: Path) -> None:
    (tmp_path / BRICK_A).unlink()
    shrunk = footprint.Tree.load(tmp_path)

    assert chosen(shrunk, (D, BRICK_A)) == [LAYOUT_TEST]


def test_a_conftest_selects_the_tests_below_it(tree) -> None:
    assert chosen(tree, (M, BRICK_CONFTEST)) == BRICK_TESTS
    assert chosen(tree, (M, ROOT_CONFTEST)) == EVERY_TEST


def test_a_helper_selects_the_tests_that_import_it(tree) -> None:
    assert chosen(tree, (M, SUPPORT_HELPER)) == [BRICK_C]


def test_a_helper_changing_what_it_imports_reaches_the_same_tests(tree) -> None:
    assert chosen(tree, (M, "ster/e.py")) == [BRICK_C]


def test_a_deleted_helper_selects_the_tests_that_write_its_name_and_the_layout_guard(tree) -> None:
    assert chosen(tree, (D, SUPPORT_HELPER)) == sorted([BRICK_C, LAYOUT_TEST])


def test_a_feature_selects_the_tests_that_bind_its_folder(tree) -> None:
    assert chosen(tree, (M, STEPS_FEATURE)) == [BRICK_STEPS]


def test_a_feature_nothing_binds_selects_everything(tree) -> None:
    assert chosen(tree, (M, "tests/features/ops/deploy.feature")) is footprint.ALL


def test_a_doc_selects_only_the_tests_that_name_it(tree) -> None:
    assert chosen(tree, (M, NOTE)) == [BRICK_DOCS]
    assert chosen(tree, (M, "docs/other.md")) == []


def test_markdown_and_ci_definitions_select_nothing_unless_a_test_names_them(tree) -> None:
    assert chosen(tree, (M, "README.md"), (M, ".github/workflows/ci.yml")) == []


@pytest.mark.parametrize("path", [PYPROJECT, "uv.lock", "scripts/gate-requirements.txt"])
def test_a_path_no_brick_owns_selects_everything(tree, path: str) -> None:
    assert chosen(tree, (M, path)) is footprint.ALL


def test_one_change_that_cannot_be_placed_makes_the_whole_selection_everything(tree) -> None:
    assert chosen(tree, (M, "ster/a.py"), (M, PYPROJECT), (M, BRICK_C)) is footprint.ALL


def test_the_selection_is_the_sorted_union_of_the_changes(tree) -> None:
    assert chosen(tree, (M, "ster/d.py"), (M, "ster/a.py"), (M, "ster/d.py")) == [BRICK_A, OTHER]


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    for name, text in PROJECT.items():
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    for args in (
        ["init", "-q"],
        ["add", "-A"],
        ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"],
    ):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)
    return tmp_path


def run_select(repo: Path, capsys, *extra: str) -> str:
    assert footprint.main(["select", "--root", str(repo), "--base", "HEAD", *extra]) == 0
    return capsys.readouterr().out


def test_the_command_lists_the_tests_one_per_line(repo: Path, capsys) -> None:
    (repo / "ster/a.py").write_text("from . import b  # changed\n")
    (repo / "ster/d.py").write_text("# changed\n")

    assert run_select(repo, capsys) == f"{BRICK_A}\n{OTHER}\n"


def test_the_command_counts_an_untracked_file(repo: Path, capsys) -> None:
    (repo / "tests/brick/test_new.py").write_text("")

    assert run_select(repo, capsys) == f"{BRICK_FILE}\n{LAYOUT_TEST}\n"


def test_the_command_says_all_when_it_cannot_narrow(repo: Path, capsys) -> None:
    (repo / PYPROJECT).write_text("[tool]\n")

    assert run_select(repo, capsys) == "ALL\n"


def test_the_command_prints_nothing_when_no_test_is_affected(repo: Path, capsys) -> None:
    (repo / "docs/other.md").write_text("changed\n")

    assert run_select(repo, capsys) == ""


def test_the_command_can_print_json(repo: Path, capsys) -> None:
    (repo / "ster/a.py").write_text("from . import b  # changed\n")
    narrowed = json.loads(run_select(repo, capsys, "--json"))
    (repo / PYPROJECT).write_text("[tool]\n")
    widened = json.loads(run_select(repo, capsys, "--json"))

    assert narrowed == {"all": False, "tests": [BRICK_A]}
    assert widened == {"all": True, "tests": []}


def test_an_unknown_base_stops_with_gits_message(repo: Path) -> None:
    with pytest.raises(SystemExit) as stopped:
        footprint.main(["select", "--root", str(repo), "--base", "no-such-ref"])

    assert "no-such-ref" in str(stopped.value)


def test_without_a_subcommand_the_numbers_are_printed(repo: Path, capsys) -> None:
    assert footprint.main(["--root", str(repo), "--json"]) == 0

    assert json.loads(capsys.readouterr().out)["test_files"] == len(EVERY_TEST)


def test_a_script_selects_the_tests_that_name_it_or_a_script_that_imports_it(tree) -> None:
    assert chosen(tree, (M, "scripts/beta.py")) == [BRICK_SCRIPTS]
    assert chosen(tree, (M, "scripts/alpha.py")) == [BRICK_SCRIPTS]


def test_a_script_no_test_names_selects_nothing(tree) -> None:
    assert chosen(tree, (M, "scripts/gamma.py")) == []


def test_a_file_beside_a_packages_modules_selects_the_tests_that_load_the_package(tree) -> None:
    assert chosen(tree, (M, ASSET)) == [PKG_TEST]


def test_a_file_beside_a_packages_modules_also_selects_the_tests_that_write_its_name(
    tree, tmp_path: Path
) -> None:
    (tmp_path / BRICK_A).write_text('PAGE = "app.js"\n')
    named = footprint.Tree.load(tmp_path)

    assert chosen(named, (M, ASSET)) == sorted([BRICK_A, PKG_TEST])


def test_a_file_in_a_folder_of_no_package_falls_back_to_the_tests_that_load_ster(tree) -> None:
    assert chosen(tree, (M, "ster/nowhere/app.js")) == sorted(set(EVERY_TEST) - {LAYOUT_TEST})


def test_a_change_to_the_import_contracts_alone_selects_the_tests_that_name_them(
    repo: Path, capsys
) -> None:
    (repo / PYPROJECT).write_text(
        '[tool.importlinter]\nroot_package = "other"\n[tool.pytest]\nx = 1\n'
    )

    assert run_select(repo, capsys).split() == [OTHER]


def test_a_change_to_any_other_table_of_the_project_file_selects_everything(
    repo: Path, capsys
) -> None:
    (repo / PYPROJECT).write_text(
        '[tool.importlinter]\nroot_package = "ster"\n[tool.pytest]\nx = 2\n'
    )

    assert run_select(repo, capsys).strip() == "ALL"


def test_the_project_file_changed_without_a_base_cannot_be_placed(tree) -> None:
    assert tree.contracts_only() is False


def test_the_values_that_differ_are_named_by_their_dotted_path() -> None:
    before = {"a": {"b": 1, "c": {"d": 2}}, "gone": 1}
    after = {"a": {"b": 1, "c": {"d": 3}}, "new": 1}

    assert sorted(footprint.changed_keys(before, after)) == ["a.c.d", "gone", "new"]


def test_a_project_file_that_is_new_cannot_be_placed(repo: Path, capsys) -> None:
    subprocess.run(["git", "rm", "-q", "--cached", PYPROJECT], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "drop"],
        cwd=repo,
        check=True,
        capture_output=True,
    )

    assert run_select(repo, capsys).strip() == "ALL"


def test_a_tooling_file_selects_the_tests_that_write_its_name(tree, tmp_path: Path) -> None:
    (tmp_path / BRICK_A).write_text('CONFIG = "eslint.config.js"\n')
    named = footprint.Tree.load(tmp_path)

    assert chosen(named, (M, "eslint.config.js")) == [BRICK_A]
    assert chosen(named, (M, "package.json")) == []


def test_a_file_of_the_agent_app_selects_its_own_tests_and_those_that_write_its_name(
    tree, tmp_path: Path
) -> None:
    (tmp_path / BRICK_A).write_text('PAGE = "agent-app/agent_app/server.py"\n')
    named = footprint.Tree.load(tmp_path)

    assert chosen(named, (M, "agent-app/agent_app/server.py")) == sorted(
        [BRICK_A, "agent-app/tests"]
    )
