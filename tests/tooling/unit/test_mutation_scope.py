"""CI runs mutmut only when a change can move the mutation score."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
_SPEC = importlib.util.spec_from_file_location(
    "mutation_scope", ROOT / "scripts" / "mutation_scope.py"
)
scope = importlib.util.module_from_spec(_SPEC)
sys.modules["mutation_scope"] = scope
_SPEC.loader.exec_module(scope)

PYPROJECT = """\
[project]
name = "demo"
dependencies = ["rdflib"]

[tool.mutmut]
only_mutate = ["ster/a.py"]
pytest_add_cli_args_test_selection = ["tests/tangled/unit/test_a.py", "-m", "mutation"]
"""


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    """A repository on `main` with one mutated file, its test and an unrelated file."""
    for path, text in {
        "pyproject.toml": PYPROJECT,
        "ster/a.py": "x = 1\n",
        "ster/other.py": "y = 1\n",
        "tests/tangled/unit/test_a.py": "def test_a(): ...\n",
        "tests/tangled/unit/test_other.py": "def test_o(): ...\n",
    }.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text)
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A")
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "base")
    _git(tmp_path, "checkout", "-q", "-b", "change")
    return tmp_path


def _change(root: Path, path: str, text: str) -> bool:
    (root / path).write_text(text)
    _git(root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-am", "change")
    return scope.campaign_needed(root, "main")


def test_a_change_to_an_unrelated_file_skips_the_campaign(repo):
    assert _change(repo, "ster/other.py", "y = 2\n") is False


def test_a_new_dependency_alone_skips_the_campaign(repo):
    assert (
        _change(repo, "pyproject.toml", PYPROJECT.replace('["rdflib"]', '["rdflib", "truststore"]'))
        is False
    )


def test_a_change_to_a_mutated_file_runs_it(repo):
    assert _change(repo, "ster/a.py", "x = 2\n") is True


def test_a_change_to_a_test_selected_for_the_mutants_runs_it(repo):
    assert _change(repo, "tests/tangled/unit/test_a.py", "def test_a(): assert True\n") is True


def test_a_change_to_a_test_that_is_not_selected_skips_it(repo):
    assert _change(repo, "tests/tangled/unit/test_other.py", "def test_o(): assert True\n") is False


def test_a_change_to_the_mutmut_configuration_runs_it(repo):
    assert _change(repo, "pyproject.toml", PYPROJECT.replace('"-m"', '"-x", "-m"')) is True


def test_a_base_without_a_pyproject_runs_it(repo):
    assert scope.campaign_needed(repo, "no-such-ref") is True


def test_the_script_prints_true_or_false(repo, capsys):
    _change(repo, "ster/other.py", "y = 3\n")
    assert scope.main(["--base", "main", "--path", str(repo)]) == 0
    assert capsys.readouterr().out.strip() == "false"


def test_the_workflow_runs_the_campaign_only_when_asked_to():
    import yaml

    job = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text())["jobs"][
        "mutation-ratchet"
    ]
    steps = {step.get("name") or step.get("uses", ""): step for step in job["steps"]}
    # run only when the change can move the score AND the gate is on for this repo (pyproject.toml)
    guarded = "steps.scope.outputs.touched == 'true' && steps.gate.outputs.status == 'run'"
    assert (
        "scripts/mutation_scope.py" in steps["Does this change touch what mutmut mutates?"]["run"]
    )
    assert "gate_config.py mutation" in steps["Is the mutation ratchet on for this repo?"]["run"]
    for name in (
        "uv sync --extra mutation --extra dev",
        "mutmut run (diff-scoped)",
        "Cache mutmut results",
    ):
        assert steps[name]["if"] == guarded, name
    assert "scripts/mutation_plan.py run" in steps["mutmut run (diff-scoped)"]["run"]
    ratchet = next(v for k, v in steps.items() if k.startswith("Mutation ratchet"))
    assert ratchet["if"] == guarded
    # scheduled and manual runs never ask: they always run the campaign
    assert 'echo "touched=true"' in steps["Does this change touch what mutmut mutates?"]["run"]
