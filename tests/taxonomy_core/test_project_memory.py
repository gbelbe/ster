"""What .ster/project.json remembers between launches.

Two answers a user should give once, not every time ster starts: whether to
look in subfolders, and which files to load read-only beside a given file.
"""

from __future__ import annotations

import json

from ster.project import Project

STER_DIR = ".ster"
GEAR_TTL = "gear.ttl"
LABELS_TTL = "labels.ttl"
UTF_8 = "utf-8"


def _project(tmp_path) -> Project:
    return Project(root=tmp_path)


def _reload(tmp_path) -> Project:
    loaded = Project.load(tmp_path)
    assert loaded is not None
    return loaded


def test_the_subfolder_answer_is_unset_until_given(tmp_path) -> None:
    assert _project(tmp_path).include_subfolders is None


def test_the_subfolder_answer_survives_a_reload(tmp_path) -> None:
    project = _project(tmp_path)
    project.include_subfolders = True
    project.save()
    assert _reload(tmp_path).include_subfolders is True


def test_the_context_chosen_for_a_file_survives_a_reload(tmp_path) -> None:
    editable, context = tmp_path / GEAR_TTL, tmp_path / "vocab" / LABELS_TTL
    context.parent.mkdir()
    for path in (editable, context):
        path.write_text("", encoding=UTF_8)
    project = _project(tmp_path)
    project.remember_context(editable, [context])
    project.save()
    assert _reload(tmp_path).remembered_context(editable) == [context]


def test_context_is_stored_relative_to_the_project(tmp_path) -> None:
    editable, context = tmp_path / GEAR_TTL, tmp_path / LABELS_TTL
    project = _project(tmp_path)
    project.remember_context(editable, [context])
    project.save()
    stored = json.loads((tmp_path / STER_DIR / "project.json").read_text())
    assert stored["context"] == {GEAR_TTL: [LABELS_TTL]}


def test_a_remembered_file_that_was_deleted_is_dropped(tmp_path) -> None:
    editable, kept, gone = (tmp_path / name for name in (GEAR_TTL, "kept.ttl", "gone.ttl"))
    for path in (editable, kept):
        path.write_text("", encoding=UTF_8)
    project = _project(tmp_path)
    project.remember_context(editable, [kept, gone])
    assert project.remembered_context(editable) == [kept]


def test_each_editable_file_keeps_its_own_context(tmp_path) -> None:
    a, b, c = (tmp_path / name for name in ("a.ttl", "b.ttl", "c.ttl"))
    for path in (a, b, c):
        path.write_text("", encoding=UTF_8)
    project = _project(tmp_path)
    project.remember_context(a, [b])
    project.remember_context(b, [c])
    assert (project.remembered_context(a), project.remembered_context(b)) == ([b], [c])


def test_an_older_project_file_without_these_keys_still_loads(tmp_path) -> None:
    (tmp_path / STER_DIR).mkdir()
    (tmp_path / STER_DIR / "project.json").write_text('{"files": [], "lang": "fr"}')
    loaded = _reload(tmp_path)
    assert (loaded.lang, loaded.include_subfolders, loaded.context) == ("fr", None, {})


# ── the metamodel file and the locked files, kept for the project ─────────────


def test_no_metamodel_is_remembered_until_one_is_chosen(tmp_path) -> None:
    assert _project(tmp_path).remembered_metamodel() is None


def test_the_metamodel_survives_a_reload_and_is_stored_relative_to_the_project(tmp_path) -> None:
    metamodel = tmp_path / "meta" / "model.ttl"
    metamodel.parent.mkdir()
    metamodel.write_text("", encoding=UTF_8)
    project = _project(tmp_path)

    project.remember_metamodel(metamodel)
    project.save()

    stored = json.loads((tmp_path / STER_DIR / "project.json").read_text())
    assert stored["metamodel"] == "meta/model.ttl"
    assert _reload(tmp_path).remembered_metamodel() == metamodel


def test_choosing_no_metamodel_is_remembered_as_none_and_not_asked_again(tmp_path) -> None:
    project = _project(tmp_path)
    assert project.metamodel_answered is False

    project.remember_metamodel(None)
    project.save()

    reloaded = _reload(tmp_path)
    assert (reloaded.metamodel_answered, reloaded.remembered_metamodel()) == (True, None)


def test_a_metamodel_that_was_deleted_is_not_offered(tmp_path) -> None:
    project = _project(tmp_path)
    project.remember_metamodel(tmp_path / "gone.ttl")

    assert project.remembered_metamodel() is None


def test_the_locked_files_survive_a_reload_relative_and_minus_deleted_ones(tmp_path) -> None:
    kept, gone = tmp_path / "kept.ttl", tmp_path / "gone.ttl"
    kept.write_text("", encoding=UTF_8)
    project = _project(tmp_path)

    project.remember_locked([kept, gone])
    project.save()

    stored = json.loads((tmp_path / STER_DIR / "project.json").read_text())
    assert stored["locked"] == ["kept.ttl", "gone.ttl"]
    assert _reload(tmp_path).remembered_locked() == [kept]


def test_forgetting_the_choices_forgets_the_metamodel_and_the_locked_files_too(tmp_path) -> None:
    project = _project(tmp_path)
    project.remember_metamodel(tmp_path / "model.ttl")
    project.remember_locked([tmp_path / "a.ttl"])

    project.forget_choices()

    assert (project.metamodel_answered, project.locked) == (False, [])
