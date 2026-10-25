"""BDD step definitions for the viz scaffold scenarios."""

from __future__ import annotations

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from typer.testing import CliRunner

from ster.cli import app

scenarios("../../features/viz/scaffold.feature")

FOLDER, RESULT = "folder", "result"


@pytest.fixture
def ctx(tmp_path):
    return {FOLDER: tmp_path}


@given(parsers.parse('a folder "{name}" holding my own file'))  # noqa: V103
def given_existing(ctx, name):
    (ctx[FOLDER] / name).mkdir()
    (ctx[FOLDER] / name / "mine.txt").write_text("keep")


@when(parsers.parse('I run "ster viz new {name}"'))  # noqa: V103
def when_run(ctx, name):
    arguments = ["viz", "new", name, "--dir", str(ctx[FOLDER])]
    ctx[RESULT] = CliRunner().invoke(app, arguments)


@then(parsers.parse('the folder "{name}" holds a package, an entry point and a conformance test'))  # noqa: V103
def then_holds(ctx, name):
    folder = ctx[FOLDER] / name
    assert "ster.viz_tools" in (folder / "pyproject.toml").read_text()
    assert (folder / "src/ster_viz_demo/__init__.py").is_file()
    assert (folder / "tests/tangled/test_conformance.py").is_file()


@then("the command says what to run next")  # noqa: V103
def then_next(ctx):
    assert "pytest" in ctx[RESULT].output


@then("the command fails saying the folder already exists")  # noqa: V103
def then_exists(ctx):
    assert ctx[RESULT].exit_code == 1
    assert "already exists" in ctx[RESULT].output


@then("my file is untouched")  # noqa: V103
def then_untouched(ctx):
    assert (ctx[FOLDER] / "ster-viz-demo" / "mine.txt").read_text() == "keep"


@then("the command fails and nothing is created")  # noqa: V103
def then_nothing(ctx):
    assert ctx[RESULT].exit_code == 1
    assert list(ctx[FOLDER].iterdir()) == []
