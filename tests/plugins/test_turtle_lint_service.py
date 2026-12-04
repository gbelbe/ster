"""turtle-lsp as the TUI's lint port: active when the program is there, the lint cached on what it was made from."""

from __future__ import annotations

from pathlib import Path

import pytest

from ster.plugins.lint import config, fixes, lint_cache, report, shapes_author
from ster.plugins.turtle_lsp import binary, runner, service
from ster.plugins.turtle_lsp.service import TurtleLint

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

SUMMARY = ({"error": 1, "warning": 0, "info": 0}, [{"severity": "error", "subject": "ex:a"}])


def test_the_facets_are_the_modules_that_hold_no_library() -> None:
    lint = TurtleLint()
    assert lint.config is config
    assert lint.report is report
    assert lint.fixes is fixes
    assert lint.shapes is shapes_author


def test_it_is_active_exactly_when_the_program_is_there(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(binary, "find", lambda: Path("/x/turtle-lsp"))
    assert TurtleLint().is_active() is True
    monkeypatch.setattr(binary, "find", lambda: None)
    assert TurtleLint().is_active() is False


def test_the_program_an_editor_can_start_is_the_one_ster_runs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(binary, "find", lambda: Path("/x/turtle-lsp"))
    assert TurtleLint().server_program() == Path("/x/turtle-lsp")
    monkeypatch.setattr(binary, "find", lambda: None)
    assert TurtleLint().server_program() is None


@pytest.mark.parametrize(
    ("active", "feature", "expected"),
    [(True, True, True), (True, False, False), (False, True, False)],
)
def test_it_enforces_when_it_is_active_and_the_feature_is_on(
    monkeypatch: pytest.MonkeyPatch, active: bool, feature: bool, expected: bool
) -> None:
    monkeypatch.setattr(binary, "find", lambda: Path("/x/turtle-lsp") if active else None)
    monkeypatch.setattr(
        config, "feature_enabled", lambda name: feature if name == "enforce" else False
    )
    assert TurtleLint().enforce_active() is expected


def test_the_overview_is_the_programs_lint_keyed_by_the_config_the_files_and_the_program(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    program = tmp_path / "turtle-lsp"
    program.write_text("#!/bin/sh\n")
    path, other, shapes = tmp_path / "a.ttl", tmp_path / "b.ttl", tmp_path / "r.shapes.ttl"
    calls: list = []
    monkeypatch.setattr(binary, "find", lambda: program)
    monkeypatch.setattr(config, "load_config", lambda: {"k": 1})
    monkeypatch.setattr(service, "shapes_author_files", lambda _path: [shapes])
    monkeypatch.setattr(service, "project_root_of", lambda _path: tmp_path)
    monkeypatch.setattr(service, "_lint", lambda p, root: (calls.append((p, root)), SUMMARY)[1])
    monkeypatch.setattr(
        lint_cache, "files_hash", lambda files: ",".join(sorted(f.name for f in files))
    )
    monkeypatch.setattr(lint_cache, "config_hash", lambda cfg: repr(sorted(cfg.items())))
    seen: list = []

    def get_or_compute(p: Path, key: str, compute):  # type: ignore[no-untyped-def]
        seen.append((p, key))
        return compute()

    monkeypatch.setattr(lint_cache, "get_or_compute", get_or_compute)
    assert TurtleLint().overview(path, (other,)) == SUMMARY
    assert calls == [(path, tmp_path)]
    [(cached_path, key)] = seen
    assert cached_path == path
    assert "b.ttl,r.shapes.ttl" in key  # the context and the shapes files are in the key
    assert str(program) in key  # a new program is a new key
    assert "'k', 1" in key  # so is the config


def test_what_only_ster_can_say_is_added_to_what_turtle_lsp_finds(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from ster.model import Concept, Taxonomy

    tax = Taxonomy()
    bad = "http://example.org/x y"
    tax.concepts = {bad: Concept(uri=bad)}  # an invalid IRI, and a concept with no label
    monkeypatch.setattr(service.store, "load", lambda _path: tax)
    monkeypatch.setattr(
        config,
        "load_config",
        lambda: {"quality": {"min_label_coverage": 1.0}, "select": [], "ignore": []},
    )
    found = {"severity": "warning", "check_id": "unused-prefix", "message": "m", "subject": ""}
    monkeypatch.setattr(runner, "lint_overview", lambda _p, _root: ({"warning": 1}, [found]))

    counts, issues = service._lint(tmp_path / "a.ttl", tmp_path)

    assert [i["check_id"] for i in issues] == [
        "unused-prefix",
        "invalid-iri",
        "label-coverage",
        "definition-coverage",
    ]
    assert counts == {"error": 1, "warning": 2, "info": 1}


def test_the_program_stamp_names_the_path_and_the_time_and_survives_a_missing_file(
    tmp_path,
) -> None:
    from ster.plugins.turtle_lsp import service

    program = tmp_path / "turtle-lsp"
    assert service._program_stamp(None) == ""
    assert service._program_stamp(program) == f"{program}:"  # not there: still a key, no crash
    program.write_text("x")
    assert service._program_stamp(program) == f"{program}:{program.stat().st_mtime_ns}"
