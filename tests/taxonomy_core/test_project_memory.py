"""What .ster/project.json remembers between launches.

Two answers a user should give once, not every time ster starts: whether to
look in subfolders, and which files the last session held (and which were locked), and an older project file folded into that.
"""

from __future__ import annotations

import json

import pytest

from ster.project import Project

STER_DIR = ".ster"
GEAR_TTL = "gear.ttl"
LABELS_TTL = "labels.ttl"
UTF_8 = "utf-8"

pytestmark = pytest.mark.mutation  # noqa: V107  # pytest reads it to select the mutation tests


def _project(tmp_path) -> Project:
    return Project(root=tmp_path)


def _reload(tmp_path) -> Project:
    loaded = Project.load(tmp_path)
    assert loaded is not None
    return loaded


def test_the_files_of_a_session_survive_a_reload(tmp_path) -> None:
    editable, context = tmp_path / GEAR_TTL, tmp_path / "vocab" / LABELS_TTL
    context.parent.mkdir()
    for path in (editable, context):
        path.write_text("", encoding=UTF_8)
    project = _project(tmp_path)
    project.remember_session(editable, [context])
    project.save()
    assert _reload(tmp_path).remembered_beside(editable) == [context]


def test_a_session_is_stored_relative_to_the_project_with_its_first_file_first(tmp_path) -> None:
    editable, context = tmp_path / GEAR_TTL, tmp_path / LABELS_TTL
    project = _project(tmp_path)
    project.remember_session(editable, [context])
    project.save()
    stored = json.loads((tmp_path / STER_DIR / "project.json").read_text())
    assert stored["session"] == [GEAR_TTL, LABELS_TTL]
    assert "context" not in stored and "unlocked" not in stored


def test_a_remembered_file_that_was_deleted_is_dropped(tmp_path) -> None:
    editable, kept, gone = (tmp_path / name for name in (GEAR_TTL, "kept.ttl", "gone.ttl"))
    for path in (editable, kept):
        path.write_text("", encoding=UTF_8)
    project = _project(tmp_path)
    project.remember_session(editable, [kept, gone])
    assert project.remembered_beside(editable) == [kept]


def test_a_session_remembers_nothing_beside_another_first_file(tmp_path) -> None:
    a, b, c = (tmp_path / name for name in ("a.ttl", "b.ttl", "c.ttl"))
    for path in (a, b, c):
        path.write_text("", encoding=UTF_8)
    project = _project(tmp_path)
    project.remember_session(a, [b])
    assert (project.remembered_beside(a), project.remembered_beside(b)) == ([b], [])


def test_a_session_whose_first_file_is_gone_remembers_nothing(tmp_path) -> None:
    gone, b = tmp_path / "gone.ttl", tmp_path / "b.ttl"
    b.write_text("", encoding=UTF_8)
    project = _project(tmp_path)
    project.remember_session(gone, [b])
    assert project.remembered_beside(b) == []


def _legacy(tmp_path, **keys) -> Project:
    (tmp_path / STER_DIR).mkdir(exist_ok=True)
    (tmp_path / STER_DIR / "project.json").write_text(json.dumps({"files": [], **keys}))
    return _reload(tmp_path)


def test_an_older_per_file_context_becomes_the_session_of_the_largest_entry(tmp_path) -> None:
    project = _legacy(
        tmp_path,
        context={"a.ttl": [], "b.ttl": ["c.ttl", "d.ttl"], "e.ttl": ["f.ttl"]},
        unlocked={"b.ttl": ["d.ttl"]},
    )
    assert project.session == ["b.ttl", "c.ttl", "d.ttl"]
    assert project.locked == ["c.ttl"]  # what was not unlocked is locked


def test_among_older_entries_of_equal_size_the_last_one_wins(tmp_path) -> None:
    project = _legacy(tmp_path, context={"a.ttl": ["b.ttl"], "c.ttl": ["d.ttl"]})
    assert project.session == ["c.ttl", "d.ttl"]


def test_locks_already_written_beside_an_older_context_are_kept(tmp_path) -> None:
    project = _legacy(tmp_path, context={"a.ttl": ["b.ttl", "c.ttl"]}, locked=["c.ttl"])
    assert project.locked == ["c.ttl"]


def test_an_older_context_with_no_entry_leaves_no_session(tmp_path) -> None:
    project = _legacy(tmp_path, context={}, locked=["x.ttl"])
    assert (project.session, project.locked) == ([], ["x.ttl"])


def test_the_older_keys_are_dropped_the_next_time_the_project_is_saved(tmp_path) -> None:
    project = _legacy(tmp_path, context={"a.ttl": ["b.ttl"]}, unlocked={"a.ttl": []})
    project.save()
    stored = json.loads((tmp_path / STER_DIR / "project.json").read_text())
    assert stored["session"] == ["a.ttl", "b.ttl"]
    assert "context" not in stored and "unlocked" not in stored


def test_a_session_written_now_wins_over_older_keys_beside_it(tmp_path) -> None:
    project = _legacy(tmp_path, session=["x.ttl", "y.ttl"], context={"a.ttl": ["b.ttl"]})
    assert project.session == ["x.ttl", "y.ttl"]


def test_an_older_project_file_without_these_keys_still_loads(tmp_path) -> None:
    (tmp_path / STER_DIR).mkdir()
    (tmp_path / STER_DIR / "project.json").write_text('{"files": [], "lang": "fr"}')
    loaded = _reload(tmp_path)
    assert (loaded.lang, loaded.session) == ("fr", [])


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
