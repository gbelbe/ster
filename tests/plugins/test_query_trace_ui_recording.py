"""The MCP switch in Config starts and stops recording where the plugin says, else beside the session."""

from __future__ import annotations

from pathlib import Path

from ster import graph_origin, project
from ster import query_trace as query_trace_core
from ster.plugins import query_trace as plugin
from ster.tui.plugins import query_trace_ui


def _record_configure(monkeypatch) -> list:
    calls: list = []
    monkeypatch.setattr(query_trace_core, "configure", lambda *args: calls.append(args))
    return calls


def test_recording_starts_in_the_folder_the_plugin_names(monkeypatch, tmp_path: Path) -> None:
    calls = _record_configure(monkeypatch)
    monkeypatch.setattr(plugin, "trace_directory", lambda path: tmp_path / "traces")

    query_trace_ui.set_recording(True, tmp_path / "a.ttl")

    assert calls == [(True, str(tmp_path / "traces"), graph_origin.payload)]


def test_recording_stops_with_the_same_folder(monkeypatch, tmp_path: Path) -> None:
    calls = _record_configure(monkeypatch)
    monkeypatch.setattr(plugin, "trace_directory", lambda path: tmp_path / "traces")

    query_trace_ui.set_recording(False, tmp_path / "a.ttl")

    assert calls == [(False, str(tmp_path / "traces"), graph_origin.payload)]


def test_without_a_folder_from_the_plugin_it_records_in_the_session_home(
    monkeypatch, tmp_path: Path
) -> None:
    calls = _record_configure(monkeypatch)
    monkeypatch.setattr(plugin, "trace_directory", lambda path: None)
    monkeypatch.setattr(project, "session_home", lambda path: tmp_path / "home")

    query_trace_ui.set_recording(True, tmp_path / "a.ttl")

    assert calls == [
        (True, str(tmp_path / "home" / ".ster" / "query-traces"), graph_origin.payload)
    ]
