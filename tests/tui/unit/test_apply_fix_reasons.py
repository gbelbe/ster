"""``_apply_fix`` returns *why* a Problems-modal fix did not apply.

The modal renders whatever comes back on the row itself, so every refusal needs a
sentence a user can act on — not a bare False that leaves the row looking untried.
"""

from __future__ import annotations

import pytest

from ster import store
from ster.core.service import CommandResult
from ster.core.validation import ValidationReport
from ster.tui.app import _READ_ONLY_MESSAGE, OntologyApp
from ster.tui.app._problems import _failure_reason
from ster.validator import ValidationIssue

TTL = """\
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix ex: <https://example.org/t#> .
ex:Scheme a skos:ConceptScheme .
ex:Tent a skos:Concept ; skos:prefLabel "Tent"@en ; skos:inScheme ex:Scheme .
"""

BAD = "https://example.org/t#Tent#"


@pytest.fixture
def app(tmp_path, monkeypatch):
    path = tmp_path / "o.ttl"
    path.write_text(TTL, encoding="utf-8")
    application = OntologyApp(store.load(path), source="o.ttl", path=path)
    # The success path schedules a save on a worker; there is no running app here,
    # and persistence is not what these tests are about.
    monkeypatch.setattr(type(application), "_schedule_save", lambda self: None)
    return application


def test_a_fix_that_lands_reports_no_reason(app):
    assert (
        app._apply_fix({"check_id": "invalid-iri", "subject": BAD}, "https://example.org/t#Tent2")
        is None
    )


def test_a_choice_identical_to_the_subject_says_there_is_nothing_to_do(app):
    """Applying the prefill unchanged builds no command at all."""
    reason = app._apply_fix({"check_id": "invalid-iri", "subject": BAD}, BAD)

    assert reason == "Nothing to apply for this fix."


def test_a_file_backed_by_nothing_reports_it_is_read_only(app):
    app._path = None

    assert app._apply_fix(
        {"check_id": "invalid-iri", "subject": BAD}, "https://example.org/t#T2"
    ) == (_READ_ONLY_MESSAGE)


def test_commands_with_no_service_report_read_only(app):
    app._service = None

    assert app._apply_fix_commands(["anything"]) == _READ_ONLY_MESSAGE


def test_a_command_that_fails_surfaces_the_services_own_message(app, monkeypatch):
    """The service's error is the useful one — "Concept not found: …" and the like."""

    failed = CommandResult("failed", error="Concept not found: t#Tent#")
    monkeypatch.setattr(type(app._service), "execute", lambda *a, **k: failed)

    assert app._apply_fix_commands(["cmd"]) == "Concept not found: t#Tent#"


def test_a_failure_with_no_message_still_says_something(app, monkeypatch):
    failed = CommandResult("failed", error="")
    monkeypatch.setattr(type(app._service), "execute", lambda *a, **k: failed)

    assert app._apply_fix_commands(["cmd"]) == "Fix failed."


# ── the reason names what the validator refused ─────────────────────────────────

GHOST_TTL = TTL + "ex:Tent skos:broader <https://example.org/t#Ghost#> .\n"


def _refused(message: str, *, severity: str = "error") -> CommandResult:
    issue = ValidationIssue(severity, "broken_ref", "https://example.org/t#Tent", message)  # type: ignore[arg-type]
    return CommandResult(
        "failed",
        error="change introduces 1 validation error(s)",
        validation=ValidationReport((issue,)),
    )


def test_a_refusal_by_the_validator_says_which_reference_breaks():
    """Regression: the row said only "change introduces 1 validation error(s)", which left
    a user pressing Apply with no way to tell what to change, so they closed the modal."""
    reason = _failure_reason(_refused("[in-memory] 'T' references unloaded URI 'G'"))

    assert reason == "change introduces 1 validation error(s): 'T' references unloaded URI 'G'"


def test_a_refusal_without_validator_details_keeps_its_own_sentence():
    result = CommandResult("failed", error="Concept not found")

    assert _failure_reason(result) == "Concept not found"


def test_a_failure_with_no_sentence_at_all_still_says_it_failed():
    assert _failure_reason(CommandResult("failed")) == "Fix failed."


def test_only_errors_are_added_to_the_reason_not_warnings():
    result = _refused("only a warning", severity="warning")

    assert _failure_reason(result) == "change introduces 1 validation error(s)"


def test_repointing_a_link_to_a_uri_nothing_defines_is_explained(tmp_path, monkeypatch):
    path = tmp_path / "o.ttl"
    path.write_text(GHOST_TTL, encoding="utf-8")
    application = OntologyApp(store.load(path), source="o.ttl", path=path)
    monkeypatch.setattr(type(application), "_schedule_save", lambda self: None)

    reason = application._apply_fix(
        {"check_id": "invalid-iri", "subject": "https://example.org/t#Ghost#"},
        "https://example.org/t#Ghost2",
    )

    assert reason is not None
    assert reason.startswith("change introduces 1 validation error(s): ")
    assert "references unloaded URI 'https://example.org/t#Ghost2'" in reason
    assert "[in-memory]" not in reason
