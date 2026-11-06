from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PR_AUTHOR_GUARDED_JOBS = 5


def test_local_ci_enforces_mutation_and_local_craftcov_reports() -> None:
    ci = (ROOT / "scripts" / "ci.sh").read_text()

    for required in (
        "mutation_run.py",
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
    # nothing is cached between mutation runs, so mutmut has no invalidation to configure
    assert "on_dependency_change" not in pyproject
    assert "cache_invalidation_files" not in pyproject


def test_github_ci_keeps_mutation_and_reporting_jobs() -> None:
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text()

    for required in (
        "mutation-ratchet:",
        "mutation_run.py",
        "check_mutation_ratchet.py",
        "craftcov-pr-comment:",
        "craftcov-sarif:",
    ):
        assert required in workflow


def test_github_ci_skips_bot_prs_by_author_not_pushing_actor() -> None:
    # Regression: a human "Update branch" on a Dependabot PR made github.actor non-bot, so the tidy gate ran on the bot commit.
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text()

    assert "github.actor" not in workflow
    assert workflow.count("github.event.pull_request.user.login") == PR_AUTHOR_GUARDED_JOBS


def _workflow() -> dict:
    import yaml  # noqa: PLC0415

    return yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text())


def _test_steps() -> dict[str, dict]:
    return {s["name"]: s for s in _workflow()["jobs"]["test"]["steps"] if "name" in s}


def test_the_merge_queue_runs_the_whole_suite_and_skips_what_needs_a_pull_request() -> None:
    workflow = _workflow()

    assert "merge_group" in workflow[True]  # PyYAML reads the key `on` as True
    for job in ("complexity", "mutation-ratchet", "behaviour-coverage", "tidy", "refactor-first"):
        assert "github.event_name == 'pull_request'" in workflow["jobs"][job]["if"]
    assert "github.event_name != 'merge_group'" in workflow["jobs"]["sonar"]["if"]


def test_a_pull_request_runs_a_selection_only_when_the_repository_variable_says_so() -> None:
    steps = _test_steps()
    restore = steps["Restore the map of the last full run"]
    pick = steps["Choose the test files this change can affect"]

    assert (
        restore["if"] == "github.event_name == 'pull_request' && vars.TEST_IMPACT_ON_PR == 'true'"
    )
    assert '"${{ vars.TEST_IMPACT_ON_PR }}" != "true"' in pick["run"]
    assert 'if [ "$picked" = "ALL" ]' in pick["run"]
    assert "scripts/test_impact.py select" in pick["run"]


def test_only_a_push_to_the_default_branch_records_and_keeps_the_map() -> None:
    steps = _test_steps()
    on_default = (
        "github.event_name == 'push' && github.ref_name == github.event.repository.default_branch"
    )

    assert steps["Record which test ran which line"]["if"] == on_default
    assert steps["Keep the map for the pull requests that follow"]["if"] == on_default
    env = steps["Run tests with coverage"]["env"]
    assert env["CONTEXTS"] == "${{ github.event_name == 'push' && '--cov-context=test' || '' }}"


def test_the_test_job_may_read_the_artifacts_of_other_runs() -> None:
    permissions = _workflow()["jobs"]["test"]["permissions"]

    assert permissions == {"contents": "read", "actions": "read"}
