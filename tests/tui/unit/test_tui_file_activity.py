"""The TUI asks a port how much a file has been edited, and shows nothing when none is installed."""

from __future__ import annotations

from pathlib import Path

from ster.tui import file_activity

COMMITS = 3


class _Known:
    def of(self, path: Path) -> dict:
        return {"last": "2026-01-02", "total": COMMITS, "last_month": 1, "asked": str(path)}


def test_without_a_source_no_file_has_any_activity(monkeypatch) -> None:
    monkeypatch.setattr(file_activity, "_installed", None)

    assert file_activity.current().of(Path("a.ttl")) is None


def test_an_installed_source_is_the_one_asked(monkeypatch) -> None:
    monkeypatch.setattr(file_activity, "_installed", None)  # put back after the test
    source = _Known()
    file_activity.install(source)

    assert file_activity.current() is source
    assert file_activity.current().of(Path("a.ttl"))["total"] == COMMITS


def test_installing_none_goes_back_to_knowing_nothing(monkeypatch) -> None:
    monkeypatch.setattr(file_activity, "_installed", _Known())
    file_activity.install(None)

    assert file_activity.current().of(Path("a.ttl")) is None
