"""The image of ster-query is built as a service should be: not as root, without a secret baked in, from what the wheel needs."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCKERFILE = (ROOT / "deploy" / "ster-query.Dockerfile").read_text(encoding="utf-8")
IGNORE = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
SECRET_NAMES = ("TOKEN", "PASSWORD", "SECRET", "KEY")


def _instructions(name: str) -> list[str]:
    return re.findall(rf"^{name}\s+(.*)$", DOCKERFILE, flags=re.MULTILINE)


def test_the_service_does_not_run_as_root():
    users = _instructions("USER")

    assert users, "no USER instruction: the container would run as root"
    assert users[-1] not in {"root", "0"}


def test_no_secret_is_baked_into_the_image():
    for line in _instructions("ENV") + _instructions("ARG"):
        names = re.findall(r"([A-Z_]+)=", line) or [line.split()[0]]
        assert not [n for n in names if any(word in n for word in SECRET_NAMES)], line


def test_it_starts_ster_query_on_the_platforms_port():
    command = _instructions("CMD")[0]

    assert "ster-query" in command
    assert "${PORT:-8080}" in command


def test_it_has_a_health_check_and_listens_on_the_port_it_exposes():
    assert _instructions("HEALTHCHECK")
    assert "8080" in _instructions("EXPOSE")[0]


def test_the_wheel_is_built_from_the_two_packages_it_ships():
    copies = " ".join(_instructions("COPY"))

    assert "ster ./ster" in copies
    assert "agent-app ./agent-app" in copies


def test_the_version_is_a_build_argument_because_the_context_has_no_git_history():
    assert re.search(r"^ARG STER_VERSION", DOCKERFILE, flags=re.MULTILINE)
    assert "SETUPTOOLS_SCM_PRETEND_VERSION=${STER_VERSION}" in DOCKERFILE


def test_the_build_context_leaves_out_history_environments_and_the_tests():
    for left_out in (".git", ".venv", "node_modules", "tests"):
        assert left_out in IGNORE


def test_what_the_wheel_needs_is_not_left_out_of_the_context():
    for needed in ("ster", "agent-app", "pyproject.toml", "README.md", "LICENSE"):
        assert needed not in IGNORE
