"""Where a session keeps its project folder."""

from __future__ import annotations

from pathlib import Path


def test_a_session_with_no_file_keeps_its_project_in_the_current_folder(tmp_path, monkeypatch):
    from ster.project import home_of, session_home

    monkeypatch.chdir(tmp_path)
    assert session_home(None) == Path.cwd()
    (tmp_path / "data").mkdir()
    file = tmp_path / "data" / "o.ttl"
    file.write_text("", encoding="utf-8")
    assert session_home(file) == home_of(file)
