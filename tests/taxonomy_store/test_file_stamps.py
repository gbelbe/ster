"""Unit tests for ster.file_stamps: which watched files were changed by someone else."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from ster.file_stamps import FileStamps

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests


def _write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")


def test_nothing_changed_at_the_start(tmp_path: Path) -> None:
    a = tmp_path / "a.ttl"
    _write(a, "one")
    assert FileStamps([a]).changed() == []


def test_a_file_with_other_content_is_reported_until_it_is_accepted(tmp_path: Path) -> None:
    a = tmp_path / "a.ttl"
    _write(a, "one")
    stamps = FileStamps([a])
    _write(a, "two")
    assert stamps.changed() == [a]
    assert stamps.changed() == [a]  # asking does not accept
    stamps.accept()
    assert stamps.changed() == []


def test_the_same_size_with_other_content_is_reported(tmp_path: Path) -> None:
    a = tmp_path / "a.ttl"
    _write(a, "one")
    stamps = FileStamps([a])
    _write(a, "two")
    os.utime(a, ns=(os.stat(a).st_atime_ns, os.stat(a).st_mtime_ns + 5))
    assert stamps.changed() == [a]


def test_a_file_touched_but_not_changed_is_not_reported(tmp_path: Path) -> None:
    a = tmp_path / "a.ttl"
    _write(a, "one")
    stamps = FileStamps([a])
    later = os.stat(a).st_mtime_ns + 10**9
    os.utime(a, ns=(later, later))
    assert stamps.changed() == []
    _write(a, "two")  # and a real change after the touch is still seen
    assert stamps.changed() == [a]


def test_only_the_files_that_changed_are_reported_in_the_order_given(tmp_path: Path) -> None:
    a, b, c = (tmp_path / n for n in ("a.ttl", "b.ttl", "c.ttl"))
    for path in (a, b, c):
        _write(path, path.name)
    stamps = FileStamps([a, b, c])
    _write(c, "new c")
    _write(a, "new a")
    assert stamps.changed() == [a, c]


def test_a_deleted_file_is_a_change_and_a_file_that_comes_back_is_another(tmp_path: Path) -> None:
    a = tmp_path / "a.ttl"
    _write(a, "one")
    stamps = FileStamps([a])
    a.unlink()
    assert stamps.changed() == [a]
    stamps.accept()
    assert stamps.changed() == []
    _write(a, "one")
    assert stamps.changed() == [a]


def test_a_file_missing_from_the_start_is_known_as_missing(tmp_path: Path) -> None:
    a = tmp_path / "a.ttl"
    stamps = FileStamps([a])
    assert stamps.changed() == []
    _write(a, "now")
    assert stamps.changed() == [a]
