from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PR_AUTHOR_GUARDED_JOBS = 5


def test_local_ci_enforces_mutation_and_local_craftcov_reports() -> None:
    ci = (ROOT / "scripts" / "ci.sh").read_text()

    for required in (
        "mutmut run",
        "check_mutation_ratchet.py",
        "craftcov_pr_comment.py",
        "--format sarif",
        "--fast",
    ):
        assert required in ci


def test_mutmut_is_a_default_dependency_and_configured_for_ster() -> None:
    pyproject = (ROOT / "pyproject.toml").read_text()

    assert '"mutmut>=' in pyproject
    assert "[tool.mutmut]" in pyproject
    assert 'source_paths = ["ster"]' in pyproject
    # scripts/mutation_plan.py decides what a change invalidates; mutmut's own reset is turned down
    assert 'on_dependency_change = "warn"' in pyproject
    assert "cache_invalidation_files" not in pyproject


def test_github_ci_keeps_mutation_and_reporting_jobs() -> None:
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text()

    for required in (
        "mutation-ratchet:",
        "mutmut run",
        "check_mutation_ratchet.py",
        "craftcov-pr-comment:",
        "craftcov-sarif:",
        "hashFiles('**/*.py', 'pyproject.toml', 'uv.lock')",
        "Force fresh mutation campaign",
        "github.base_ref || 'main'",
    ):
        assert required in workflow


def test_github_ci_skips_bot_prs_by_author_not_pushing_actor() -> None:
    # Regression: a human "Update branch" on a Dependabot PR made github.actor non-bot, so the tidy gate ran on the bot commit.
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text()

    assert "github.actor" not in workflow
    assert workflow.count("github.event.pull_request.user.login") == PR_AUTHOR_GUARDED_JOBS


def test_local_ci_supports_a_fresh_mutation_campaign() -> None:
    ci = (ROOT / "scripts" / "ci.sh").read_text()

    assert "--fresh" in ci
    assert "rm -rf mutants" in ci
