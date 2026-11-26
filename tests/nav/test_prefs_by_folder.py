"""A language setting belongs to the project a file is in, so every file of it shares it."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from ster.nav import prefs


@pytest.fixture
def stores(tmp_path: Path, monkeypatch) -> tuple[Path, Path]:
    """The two preference files, in a folder of their own (the suite redirects them from the real ones)."""
    lang, configured = tmp_path / "config" / "lang.json", tmp_path / "config" / "configured.json"
    monkeypatch.setattr(prefs, "_lang_prefs_path", lambda: lang)
    monkeypatch.setattr(prefs, "_configured_langs_path", lambda: configured)
    return lang, configured


def _file(folder: Path, name: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text("", encoding="utf-8")
    return path


def test_a_display_language_saved_for_one_file_applies_to_the_file_beside_it(
    tmp_path, stores
) -> None:
    prefs._save_lang_pref(_file(tmp_path / "onto", "a.ttl"), "fr")

    assert prefs._load_lang_pref(_file(tmp_path / "onto", "b.ttl")) == "fr"


def test_a_display_language_does_not_reach_another_folder(tmp_path, stores) -> None:
    prefs._save_lang_pref(_file(tmp_path / "onto", "a.ttl"), "fr")

    assert prefs._load_lang_pref(_file(tmp_path / "other", "a.ttl")) is None


def test_a_display_language_saved_per_file_by_an_earlier_version_is_still_read(
    tmp_path, stores
) -> None:
    path = _file(tmp_path / "onto", "a.ttl")
    stores[0].parent.mkdir(parents=True)
    stores[0].write_text(json.dumps({str(path.resolve()): "de"}), encoding="utf-8")

    assert prefs._load_lang_pref(path) == "de"


def test_the_projects_language_wins_over_an_earlier_per_file_one(tmp_path, stores) -> None:
    path = _file(tmp_path / "onto", "a.ttl")
    stores[0].parent.mkdir(parents=True)
    stores[0].write_text(
        json.dumps({str(path.resolve()): "de", str(path.resolve().parent): "es"}), encoding="utf-8"
    )

    assert prefs._load_lang_pref(path) == "es"


def test_saving_a_display_language_replaces_the_files_own_earlier_entry(tmp_path, stores) -> None:
    path, other = _file(tmp_path / "onto", "a.ttl"), _file(tmp_path / "elsewhere", "z.ttl")
    stores[0].parent.mkdir(parents=True)
    stores[0].write_text(
        json.dumps({str(path.resolve()): "de", str(other.resolve()): "it"}), encoding="utf-8"
    )

    prefs._save_lang_pref(path, "fr")

    assert json.loads(stores[0].read_text(encoding="utf-8")) == {
        str(path.resolve().parent): "fr",
        str(other.resolve()): "it",
    }


def test_no_saved_language_is_none_and_an_unreadable_store_is_too(tmp_path, stores) -> None:
    path = _file(tmp_path / "onto", "a.ttl")
    assert prefs._load_lang_pref(path) is None

    stores[0].parent.mkdir(parents=True)
    stores[0].write_text("{not json", encoding="utf-8")
    assert prefs._load_lang_pref(path) is None


def test_configured_languages_saved_for_one_file_apply_to_the_file_beside_it(
    tmp_path, stores
) -> None:
    prefs.save_configured_langs(_file(tmp_path / "onto", "a.ttl"), ["en", "fr"])

    assert prefs.load_configured_langs(_file(tmp_path / "onto", "b.ttl")) == ["en", "fr"]


def test_configured_languages_do_not_reach_another_folder(tmp_path, stores) -> None:
    prefs.save_configured_langs(_file(tmp_path / "onto", "a.ttl"), ["en", "fr"])

    assert prefs.load_configured_langs(_file(tmp_path / "other", "a.ttl")) == []


def test_configured_languages_saved_per_file_by_an_earlier_version_are_still_read(
    tmp_path, stores
) -> None:
    path = _file(tmp_path / "onto", "a.ttl")
    stores[1].parent.mkdir(parents=True)
    stores[1].write_text(json.dumps({str(path.resolve()): ["en", "de"]}), encoding="utf-8")

    assert prefs.load_configured_langs(path) == ["en", "de"]


def test_the_projects_configured_languages_win_over_an_earlier_per_file_list(
    tmp_path, stores
) -> None:
    path = _file(tmp_path / "onto", "a.ttl")
    stores[1].parent.mkdir(parents=True)
    stores[1].write_text(
        json.dumps({str(path.resolve()): ["en"], str(path.resolve().parent): ["en", "es"]}),
        encoding="utf-8",
    )

    assert prefs.load_configured_langs(path) == ["en", "es"]


def test_saving_configured_languages_replaces_the_files_own_earlier_entry(tmp_path, stores) -> None:
    path = _file(tmp_path / "onto", "a.ttl")
    stores[1].parent.mkdir(parents=True)
    stores[1].write_text(json.dumps({str(path.resolve()): ["en"]}), encoding="utf-8")

    prefs.save_configured_langs(path, ["en", "fr"])

    assert json.loads(stores[1].read_text(encoding="utf-8")) == {
        str(path.resolve().parent): ["en", "fr"]
    }


def test_a_configured_languages_entry_that_is_not_a_list_is_ignored(tmp_path, stores) -> None:
    path = _file(tmp_path / "onto", "a.ttl")
    stores[1].parent.mkdir(parents=True)
    stores[1].write_text(json.dumps({str(path.resolve().parent): "en"}), encoding="utf-8")

    assert prefs.load_configured_langs(path) == []


def _repository(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=folder, check=True)
    return folder.resolve()


def test_files_in_different_subfolders_of_one_repository_share_the_settings(
    tmp_path, stores
) -> None:
    repository = _repository(tmp_path / "repo")
    prefs._save_lang_pref(_file(repository / "ontology", "a.ttl"), "fr")
    prefs.save_configured_langs(_file(repository / "ontology", "a.ttl"), ["en", "fr"])

    assert prefs._load_lang_pref(_file(repository / "vocab" / "deep", "b.ttl")) == "fr"
    assert prefs.load_configured_langs(_file(repository / "vocab", "b.ttl")) == ["en", "fr"]


def test_the_settings_of_a_repository_are_kept_under_its_root(tmp_path, stores) -> None:
    repository = _repository(tmp_path / "repo")

    prefs._save_lang_pref(_file(repository / "ontology", "a.ttl"), "fr")

    assert json.loads(stores[0].read_text(encoding="utf-8")) == {str(repository): "fr"}


def test_two_repositories_keep_their_own_settings(tmp_path, stores) -> None:
    first, second = _repository(tmp_path / "one"), _repository(tmp_path / "two")
    prefs._save_lang_pref(_file(first, "a.ttl"), "fr")

    assert prefs._load_lang_pref(_file(second, "a.ttl")) is None
