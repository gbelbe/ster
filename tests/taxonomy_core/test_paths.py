"""ster.paths: the one place that says where ster's settings and caches live."""

from __future__ import annotations

from pathlib import Path

import pytest

from ster import paths

CONFIG_DIR = ".config"

OVERRIDE_PARENT = "elsewhere"


def test_the_config_folder_follows_the_environment(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv(paths.CONFIG_HOME_ENV, str(tmp_path / OVERRIDE_PARENT))

    assert paths.config_dir() == tmp_path / OVERRIDE_PARENT


def test_the_cache_folder_follows_the_environment(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv(paths.CACHE_HOME_ENV, str(tmp_path / OVERRIDE_PARENT))

    assert paths.cache_dir() == tmp_path / OVERRIDE_PARENT


def test_without_the_environment_the_folders_are_under_the_home(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv(paths.CONFIG_HOME_ENV)
    monkeypatch.delenv(paths.CACHE_HOME_ENV)
    monkeypatch.setattr(Path, "home", staticmethod(lambda: tmp_path))

    assert paths.config_dir() == tmp_path / CONFIG_DIR / "ster"
    assert paths.cache_dir() == tmp_path / ".cache" / "ster"


def test_an_empty_environment_variable_is_no_override(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv(paths.CONFIG_HOME_ENV, "")
    monkeypatch.setattr(Path, "home", staticmethod(lambda: tmp_path))

    assert paths.config_dir() == tmp_path / CONFIG_DIR / "ster"


def test_the_test_run_is_sandboxed_away_from_the_real_home() -> None:
    real = Path.home() / CONFIG_DIR / "ster"

    assert paths.config_dir() != real
    assert real not in paths.config_dir().parents


def test_no_other_module_spells_the_home_folder_itself() -> None:
    """A module that builds ``~/.config/ster`` on its own would ignore the sandbox and the override."""
    package = Path(paths.__file__).parent
    offenders = [
        str(source.relative_to(package))
        for source in sorted(package.rglob("*.py"))
        if source != Path(paths.__file__) and "Path.home()" in source.read_text(encoding="utf-8")
    ]

    assert offenders == []


def test_home_is_the_users_home_folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)

    assert paths.home() == tmp_path
