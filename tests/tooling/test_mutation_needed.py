"""The mutation run is skipped only when the diff cannot give the ratchet anything to score."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import mutation_needed as mn  # noqa: E402

MUTATED = ["ster/query_shaping.py", "ster/live_source.py"]
SOURCE = ["ster"]


def test_a_mutated_file_changing_needs_the_run() -> None:
    assert mn.needed(["ster/live_source.py"], MUTATED, SOURCE) is True


def test_an_unmutated_file_changing_does_not() -> None:
    assert mn.needed(["ster/tui/app/_detail.py", "docs/a.md"], MUTATED, SOURCE) is False


def test_an_empty_change_does_not() -> None:
    assert mn.needed([], MUTATED, SOURCE) is False


def test_a_change_to_the_ratchet_needs_the_run() -> None:
    assert mn.needed(["scripts/check_mutation_ratchet.py"], MUTATED, SOURCE) is True


def test_a_change_to_the_mutation_settings_needs_the_run() -> None:
    assert mn.needed(["pyproject.toml"], MUTATED, SOURCE, settings_changed=True) is True


def test_a_pyproject_change_outside_the_mutation_settings_does_not() -> None:
    assert mn.needed(["pyproject.toml"], MUTATED, SOURCE, settings_changed=False) is False


def test_without_a_list_any_python_file_under_the_source_paths_needs_it() -> None:
    assert mn.needed(["ster/a/b.py"], None, SOURCE) is True


def test_without_a_list_a_file_outside_the_source_paths_or_not_python_does_not() -> None:
    assert mn.needed(["scripts/x.py", "ster/data.json", "sterile/a.py"], None, SOURCE) is False


def test_the_settings_are_read_from_the_mutmut_table(tmp_path: Path) -> None:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text('[tool.mutmut]\nonly_mutate = ["ster/a.py"]\nsource_paths = ["ster"]\n')
    assert mn.mutmut_settings(pyproject) == (["ster/a.py"], ["ster"])


def test_a_missing_table_means_every_file_of_the_project(tmp_path: Path) -> None:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text("[tool.other]\nx = 1\n")
    assert mn.mutmut_settings(pyproject) == (None, ["."])


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.email", "t@t")
    _git(tmp_path, "config", "user.name", "t")
    (tmp_path / "pyproject.toml").write_text(
        '[tool.mutmut]\nonly_mutate = ["ster/a.py"]\nsource_paths = ["ster"]\n'
    )
    (tmp_path / "ster").mkdir()
    (tmp_path / "ster" / "a.py").write_text("x = 1\n")
    (tmp_path / "ster" / "b.py").write_text("y = 1\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "base")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_main_says_skipped_with_exit_one_when_nothing_mutated_changed(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / "ster" / "b.py").write_text("y = 2\n")
    assert mn.main(["--base", "HEAD"]) == 1
    assert "skipped" in capsys.readouterr().out


def test_main_says_needed_with_exit_zero_when_a_mutated_file_changed(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / "ster" / "a.py").write_text("x = 2\n")
    assert mn.main(["--base", "HEAD"]) == 0
    assert "needed" in capsys.readouterr().out


def test_main_runs_when_git_cannot_list_the_changes(repo: Path) -> None:
    assert mn.main(["--base", "no-such-ref"]) == 0


def test_main_skips_when_pyproject_changed_outside_the_mutation_table(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / "pyproject.toml").write_text(
        '[tool.mutmut]\nonly_mutate = ["ster/a.py"]\nsource_paths = ["ster"]\n\n[tool.other]\nx = 1\n'
    )
    assert mn.main(["--base", "HEAD"]) == 1
    assert "skipped" in capsys.readouterr().out


def test_main_runs_when_pyproject_changed_the_mutation_table(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / "pyproject.toml").write_text(
        '[tool.mutmut]\nonly_mutate = ["ster/a.py", "ster/b.py"]\nsource_paths = ["ster"]\n'
    )
    assert mn.main(["--base", "HEAD"]) == 0
    assert "needed" in capsys.readouterr().out


def test_settings_changed_is_true_when_the_base_has_no_pyproject(repo: Path) -> None:
    assert mn.settings_changed("no-such-ref", repo / "pyproject.toml") is True
