"""scripts/import_footprint.py: the import tangle, and how far a test file reaches."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "import_footprint.py"
_SPEC = importlib.util.spec_from_file_location("import_footprint", SCRIPT)
assert _SPEC and _SPEC.loader
footprint = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(footprint)

TANGLED_PAIR = 2  # a and b import each other
CONFTEST_REACH = 2  # ster and ster.c
WIDE_CONFTEST_REACH = 4  # ster, ster.a, ster.b (a imports b), ster.c
TEST_REACH = 4  # ster, ster.a, ster.b, plus what conftest loads (ster.c)
ALONE = "tests_standing_alone"
LIMIT = "STANDS_ALONE"
IMPORTS_C = "from ster import c\n"
BRICK_FILES = {
    "tests/brick/__init__.py": "",
    "tests/brick/conftest.py": "",
    "tests/brick/test_y.py": IMPORTS_C,
}
OWN_REACH = 3  # ster, ster.a, ster.b: what the test file loads without conftest


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """ster.a and ster.b import each other (one inside a function); ster.c stands alone."""
    files = {
        "ster/__init__.py": "",
        "ster/a.py": "from . import b\n",
        "ster/b.py": "def late():\n    from . import a\n    return a\n",
        "ster/c.py": "",
        "tests/__init__.py": "",
        "tests/conftest.py": IMPORTS_C,
        "tests/test_x.py": "from ster import a\n",
    }
    for name, text in files.items():
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    return tmp_path


def test_modules_that_import_each_other_form_a_group_even_through_a_function(project) -> None:
    assert footprint.summarize(project)["largest_cycle_group"] == TANGLED_PAIR


def test_a_module_that_nothing_loops_back_to_is_not_in_the_group(project) -> None:
    graph = footprint.build_graph(footprint.find_modules(project))

    assert {"ster.a", "ster.b"} in footprint.cycle_groups(graph)
    assert {"ster.c"} in footprint.cycle_groups(graph)


def test_conftest_reaches_what_it_imports_and_the_packages_above_it(project) -> None:
    assert footprint.summarize(project)["conftest_reach"] == CONFTEST_REACH


def test_a_test_file_reaches_its_own_imports_and_conftests(project) -> None:
    summary = footprint.summarize(project)

    assert (summary["test_files"], summary["test_reach_median"]) == (1, TEST_REACH)
    assert summary["test_reach_max"] == TEST_REACH


def test_a_test_file_is_also_measured_without_what_conftest_loads(project) -> None:
    summary = footprint.summarize(project)

    assert summary["test_own_reach_median"] == OWN_REACH
    assert summary[ALONE] == 1  # three modules is well under the limit


def test_a_test_file_that_reaches_more_than_the_limit_does_not_stand_alone(
    project, monkeypatch
) -> None:
    monkeypatch.setattr(footprint, LIMIT, OWN_REACH - 1)

    assert footprint.summarize(project)[ALONE] == 0


def test_a_test_file_at_the_limit_stands_alone(project, monkeypatch) -> None:
    monkeypatch.setattr(footprint, LIMIT, OWN_REACH)

    assert footprint.summarize(project)[ALONE] == 1


def test_a_relative_import_resolves_against_the_package_it_sits_in(project) -> None:
    known = footprint.find_modules(project)

    assert footprint.build_graph(known)["ster.a"] >= {"ster.b"}


def test_the_text_report_names_each_number(project) -> None:
    text = footprint.render(footprint.summarize(project))

    assert "largest cycle group ......... 2" in text
    assert "median 4, max 4" in text


def test_the_command_line_can_print_json(project, capsys) -> None:
    assert footprint.main(["--root", str(project), "--json"]) == 0

    assert json.loads(capsys.readouterr().out)["largest_cycle_group"] == TANGLED_PAIR


def test_a_project_without_tests_has_no_reach(tmp_path) -> None:
    (tmp_path / "ster").mkdir()
    (tmp_path / "ster" / "__init__.py").write_text("")
    (tmp_path / "tests").mkdir()

    summary = footprint.summarize(tmp_path)

    assert (summary["test_files"], summary["test_reach_median"]) == (0, 0)


def _add(project: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        target = project / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)


def test_a_brick_with_a_conftest_of_its_own_does_not_take_the_root_one(project) -> None:
    _add(project, BRICK_FILES)
    graph = footprint.build_graph(footprint.find_modules(project))

    assert footprint.conftest_of("tests.brick.test_y", graph) == "tests.brick.conftest"
    assert footprint.conftest_of("tests.test_x", graph) == "tests.conftest"
    assert footprint._reach_sizes(graph, ["tests.brick.test_y"], {"ster", "ster.c"}, True) == [2]


def test_a_test_with_no_conftest_above_it_has_none(project) -> None:
    graph = footprint.build_graph(footprint.find_modules(project))

    assert footprint.conftest_of("other.test_z", graph) is None


def test_the_largest_conftest_is_reported_not_just_the_root_one(project) -> None:
    _add(
        project,
        {
            "tests/wide/__init__.py": "",
            "tests/wide/conftest.py": "from ster import a, c\n",
            "tests/wide/test_w.py": "",
        },
    )

    assert footprint.summarize(project)["conftest_reach"] == WIDE_CONFTEST_REACH


def test_a_brick_file_runs_alone_when_it_and_its_conftest_stay_small(project, monkeypatch) -> None:
    _add(project, BRICK_FILES)
    monkeypatch.setattr(footprint, LIMIT, OWN_REACH)

    summary = footprint.summarize(project)

    assert (
        summary["tests_run_alone"] == 1
    )  # the brick file; test_x reaches TEST_REACH through the root conftest
