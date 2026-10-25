"""ster viz new: the skeleton is valid, refuses to overwrite, and passes the suite it ships."""

from __future__ import annotations

import ast
import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
from typer.testing import CliRunner

from ster.cli import app
from ster.viz_kit import scaffold

DEMO = "demo"
TWO_WORDS = "time-line"
DIR_OPTION = "--dir"
DEMO_TOOL = "src/ster_viz_demo/__init__.py"
LINE_TOOL = "src/ster_viz_time_line/__init__.py"
ENTRY_POINTS = "[ster.viz_tools]\n{name} = {package}:{cls}\n"


def installed(folder: Path, name: str, package: str, cls: str, where: Path) -> list[str]:
    """Make *folder*'s tool look pip-installed: a dist-info with its entry point, and its src on the path."""
    info = where / f"ster_viz_{name}-0.1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(
        f"Metadata-Version: 2.1\nName: ster-viz-{name}\nVersion: 0.1.0\n"
    )
    (info / "entry_points.txt").write_text(ENTRY_POINTS.format(name=name, package=package, cls=cls))
    return [str(where), str(folder / "src")]


def run_suite(folder: Path, extra_path: list[str]) -> subprocess.CompletedProcess[str]:
    paths = [*extra_path, *[p for p in sys.path if p]]
    return subprocess.run(
        [sys.executable, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider"],
        cwd=folder,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": os.pathsep.join(paths)},
        check=False,
    )


def test_the_skeleton_names_the_files_of_a_python_package_with_an_entry_point():
    files = scaffold.render(DEMO)
    assert sorted(files) == [
        "README.md",
        "pyproject.toml",
        DEMO_TOOL,
        "src/ster_viz_demo/static/demo.css",
        "tests/tangled/test_conformance.py",
    ]
    project = tomllib.loads(files["pyproject.toml"])
    assert project["project"]["entry-points"]["ster.viz_tools"] == {DEMO: "ster_viz_demo:DemoTool"}
    assert project["project"]["name"] == "ster-viz-demo"


def test_a_name_of_several_words_gives_a_package_and_a_class_name():
    files = scaffold.render(TWO_WORDS)
    assert LINE_TOOL in files
    assert "class TimeLineTool:" in files[LINE_TOOL]
    assert 'name="time-line"' in files[LINE_TOOL]


def test_every_generated_python_file_is_valid_python():
    for path, text in scaffold.render(DEMO).items():
        if path.endswith(".py"):
            ast.parse(text)


@pytest.mark.parametrize("name", ["", "Demo", "my tool", "2d", "a_b"])
def test_a_bad_name_is_refused(name):
    with pytest.raises(ValueError, match="view"):
        scaffold.render(name)


def test_create_writes_the_files_under_a_folder_named_after_the_tool(tmp_path):
    folder = scaffold.create(DEMO, tmp_path)
    assert folder == tmp_path / "ster-viz-demo"
    assert (folder / DEMO_TOOL).is_file()


def test_create_never_overwrites_an_existing_folder(tmp_path):
    folder = scaffold.create(DEMO, tmp_path)
    (folder / "mine.txt").write_text("keep")
    with pytest.raises(FileExistsError, match="already exists"):
        scaffold.create(DEMO, tmp_path)
    assert (folder / "mine.txt").read_text() == "keep"


def test_the_command_creates_the_tool_and_says_what_to_do_next(tmp_path):
    result = CliRunner().invoke(app, ["viz", "new", DEMO, DIR_OPTION, str(tmp_path)])
    assert result.exit_code == 0
    assert (tmp_path / "ster-viz-demo/pyproject.toml").is_file()
    assert "pipinstall-e.&&pytest" in "".join(result.output.split())  # rich wraps long lines


def test_the_command_refuses_a_bad_name_and_an_existing_folder(tmp_path):
    runner = CliRunner()
    bad = runner.invoke(app, ["viz", "new", "Bad Name", DIR_OPTION, str(tmp_path)])
    assert bad.exit_code == 1
    assert "view name" in bad.output
    runner.invoke(app, ["viz", "new", DEMO, DIR_OPTION, str(tmp_path)])
    again = runner.invoke(app, ["viz", "new", DEMO, DIR_OPTION, str(tmp_path)])
    assert again.exit_code == 1
    assert "already exists" in again.output


@pytest.mark.parametrize(
    ("name", "package", "cls"),
    [(DEMO, "ster_viz_demo", "DemoTool"), (TWO_WORDS, "ster_viz_time_line", "TimeLineTool")],
)
def test_the_generated_tool_passes_the_suite_with_no_edit(tmp_path, name, package, cls):
    folder = scaffold.create(name, tmp_path)
    extra = installed(folder, name, package, cls, tmp_path)
    done = run_suite(folder, extra)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "8 passed" in done.stdout


def test_the_suite_says_what_an_edit_breaks(tmp_path):
    folder = scaffold.create(DEMO, tmp_path)
    tool = folder / DEMO_TOOL
    tool.write_text(tool.read_text().replace("if not profile.row_count:", "if False:"))
    done = run_suite(folder, installed(folder, DEMO, "ster_viz_demo", "DemoTool", tmp_path))
    assert done.returncode != 0
    assert "test_offer" in done.stdout
    assert "1 failed, 7 passed" in done.stdout
