"""Unit tests for the lint's pure helpers + global config."""

from __future__ import annotations

import pytest

from ster.plugins.semanticlint import config, report


@pytest.fixture(autouse=True)
def _isolate_quality(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "_config_path", lambda: tmp_path / "quality.json")


# ── report (pure grouping) ──────────────────────────────────────────────────────

_ISSUES = [
    {"severity": "warning", "check_id": "OWL001", "message": "no domain", "subject": "u:P"},
    {"severity": "error", "check_id": "SKO001", "message": "dup", "subject": "u:C"},
    {"severity": "info", "check_id": "QUA002", "message": "def", "subject": "u:C"},
    {"severity": "error", "check_id": "RDF001", "message": "syntax", "subject": ""},  # global
]


def test_issues_by_subject_drops_subjectless_issues() -> None:
    grouped = report.issues_by_subject(_ISSUES)
    assert set(grouped) == {"u:P", "u:C"}  # the empty-subject global one is excluded
    assert len(grouped["u:C"]) == 2


def test_worst_by_subject_picks_the_most_severe() -> None:
    worst = report.worst_by_subject(_ISSUES)
    assert worst == {"u:P": "warning", "u:C": "error"}  # error beats info for u:C


def test_worst_severity_of_empty_is_none() -> None:
    assert report.worst_severity([]) is None


# ── config (global quality.json) ────────────────────────────────────────────────


def test_load_config_fills_defaults() -> None:
    cfg = config.load_config()
    assert cfg["fail_on"] == "error"
    assert cfg["quality"]["min_label_coverage"] == 1.0
    assert cfg["features"] == {
        "icons": True,
        "detail": True,
        "quality_block": True,
        "check_on_open": True,  # scan the file for errors on open
        "enforce": True,  # write-side authoring: shapes are enforced unless turned off
    }


def test_save_config_merges_and_round_trips() -> None:
    config.save_config({"fail_on": "warning"})
    config.save_config({"quality": {"min_label_coverage": 0.5}})
    cfg = config.load_config()
    assert cfg["fail_on"] == "warning"  # first write preserved
    assert cfg["quality"]["min_label_coverage"] == 0.5
    assert cfg["quality"]["min_definition_coverage"] == 0.5  # default kept


def test_feature_toggle_round_trips() -> None:
    assert config.feature_enabled("icons") is True
    config.set_feature("icons", False)
    assert config.feature_enabled("icons") is False
    assert config.feature_enabled("detail") is True  # untouched


def test_quality_summary_fields_counts_by_severity() -> None:
    from ster.tui.plugins.semanticlint_ui import hooks

    fields = hooks.quality_summary_fields({"error": 2, "warning": 1, "info": 0}, title="Q")
    by_key = {f.key: f.value for f in fields}
    assert by_key.get("stq:error") == "2" and by_key.get("stq:warning") == "1"


def test_quality_summary_fields_clean_shows_no_issues_row() -> None:
    from ster.tui.plugins.semanticlint_ui import hooks

    fields = hooks.quality_summary_fields({}, title="Q")
    assert any(f.key == "stq:clean" for f in fields)


# ── quality.json ↔ onto-ci.yml alignment ────────────────────────────────────────


PROJECT_DEFINITIONS, GLOBAL_LABELS = 0.1, 0.9


def test_the_project_config_overlays_onto_ci_yml_on_the_global_one(tmp_path) -> None:
    config.save_config(
        {"fail_on": "warning", "select": ["skos"], "quality": {"min_label_coverage": 0.9}}
    )
    (tmp_path / "onto-ci.yml").write_text(
        "fail_on: info\nignore: [multiple-labels]\nquality:\n  min_definition_coverage: 0.1\n",
        encoding="utf-8",
    )
    cfg = config.load_project_config(tmp_path)
    assert cfg["fail_on"] == "info"  # the project names it
    assert cfg["ignore"] == ["multiple-labels"]
    assert cfg["select"] == ["skos"]  # the project does not: the global one stays
    assert cfg["quality"]["min_definition_coverage"] == PROJECT_DEFINITIONS
    assert cfg["quality"]["min_label_coverage"] == GLOBAL_LABELS  # keys merge, not replace
    assert cfg["features"] == config.load_config()["features"]


@pytest.mark.parametrize("text", ["- a\n- b\n", "fail_on: [unclosed\n", ""])
def test_a_project_file_that_is_not_a_mapping_leaves_the_global_config(tmp_path, text) -> None:
    config.save_config({"fail_on": "warning"})
    (tmp_path / "onto-ci.yml").write_text(text, encoding="utf-8")
    assert config.load_project_config(tmp_path) == config.load_config()


def test_a_folder_without_onto_ci_yml_has_the_global_config(tmp_path) -> None:
    config.save_config({"fail_on": "warning"})
    assert config.load_project_config(tmp_path) == config.load_config()


def test_write_onto_ci_exports_shared_keys_only(tmp_path) -> None:
    import yaml

    config.save_config(
        {
            "fail_on": "warning",
            "select": ["SKO"],
            "ignore": ["QUA002"],
            "quality": {"min_label_coverage": 0.5, "languages": ["en", "fr"]},
        }
    )
    path = config.write_onto_ci(tmp_path)
    assert path == tmp_path / "onto-ci.yml"
    data = yaml.safe_load(path.read_text())
    assert data["fail_on"] == "warning"
    assert data["select"] == ["SKO"] and data["ignore"] == ["QUA002"]
    assert data["quality"]["min_label_coverage"] == 0.5
    assert "features" not in data  # UI-only block is not exported to CI


def test_shapes_are_enforced_when_nothing_was_configured() -> None:
    assert config.feature_enabled("enforce") is True


def test_enforcement_can_still_be_turned_off_and_back_on() -> None:
    config.set_feature("enforce", False)
    assert config.feature_enabled("enforce") is False
    assert config.load_config()["features"]["enforce"] is False

    config.set_feature("enforce", True)
    assert config.feature_enabled("enforce") is True


def test_an_unknown_feature_stays_off() -> None:
    assert config.feature_enabled("something-new") is False
