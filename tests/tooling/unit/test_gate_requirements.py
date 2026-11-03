"""The gate's tool pins in scripts/gate-requirements.txt agree with uv.lock.

The craft-gate jobs run ruff, pylint, mutmut and the rest at the versions listed
in scripts/gate-requirements.txt, so a release cannot change a verdict between
the base and the head of a pull request. Dependabot bumps that file alone, and
uv.lock then keeps the older version: the gate and the project's own lock
disagree about what "pylint" means. The file's header promises a test that fails
until the two agree; this is that test.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[3]
_GATE_REQUIREMENTS = _ROOT / "scripts" / "gate-requirements.txt"
_UV_LOCK = _ROOT / "uv.lock"

_PIN = re.compile(r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)==(?P<version>[^\s;#]+)")


def _normalize(name: str) -> str:
    """PEP 503 name normalisation, so ``PyYAML`` and ``pyyaml`` are one package."""
    return re.sub(r"[-_.]+", "-", name).lower()


def _pins(requirements_text: str) -> dict[str, str]:
    """Return ``{normalised name: pinned version}`` for every ``name==version`` line."""
    pins: dict[str, str] = {}
    for line in requirements_text.splitlines():
        match = _PIN.match(line.strip())
        if match:
            pins[_normalize(match["name"])] = match["version"]
    return pins


def _locked_versions(lock_text: str) -> dict[str, set[str]]:
    """Return ``{normalised name: every version uv.lock resolves}``.

    The project itself, and a source tree that is not versioned, have no
    ``version`` key; they cannot be pinned, so they are skipped.
    """
    versions: dict[str, set[str]] = {}
    for package in tomllib.loads(lock_text)["package"]:
        if "version" in package:
            versions.setdefault(_normalize(package["name"]), set()).add(package["version"])
    return versions


def _disagreements(requirements_text: str, lock_text: str) -> list[str]:
    """Describe each pin that uv.lock does not resolve to, one line per pin."""
    locked = _locked_versions(lock_text)
    problems: list[str] = []
    for name, version in _pins(requirements_text).items():
        if name not in locked:
            problems.append(f"{name}=={version}: not in uv.lock")
        elif version not in locked[name]:
            problems.append(f"{name}=={version}: uv.lock resolves {sorted(locked[name])}")
    return problems


def test_every_gate_pin_is_the_version_uv_lock_resolves() -> None:
    problems = _disagreements(
        _GATE_REQUIREMENTS.read_text(encoding="utf-8"), _UV_LOCK.read_text(encoding="utf-8")
    )
    assert problems == [], "scripts/gate-requirements.txt and uv.lock disagree: " + "; ".join(
        problems
    )


def test_the_gate_file_pins_at_least_one_tool() -> None:
    assert _pins(_GATE_REQUIREMENTS.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("requirements", "lock", "expected"),
    [
        pytest.param(
            "pylint==4.1.3\n",
            '[[package]]\nname = "pylint"\nversion = "4.1.3"\n',
            [],
            id="agreeing-pin-is-clean",
        ),
        pytest.param(
            "pylint==4.1.3\n",
            '[[package]]\nname = "pylint"\nversion = "4.0.9"\n',
            ["pylint==4.1.3: uv.lock resolves ['4.0.9']"],
            id="bumped-gate-file-alone-is-reported",
        ),
        pytest.param(
            "ruff==0.17.3\n",
            '[[package]]\nname = "pylint"\nversion = "4.1.3"\n',
            ["ruff==0.17.3: not in uv.lock"],
            id="pin-missing-from-lock-is-reported",
        ),
        pytest.param(
            "PyYAML==6.0.3\n",
            '[[package]]\nname = "pyyaml"\nversion = "6.0.3"\n',
            [],
            id="names-compare-after-pep503-normalisation",
        ),
        pytest.param(
            "pylint==4.1.3\n",
            '[[package]]\nname = "ster"\nsource = { editable = "." }\n'
            '[[package]]\nname = "pylint"\nversion = "4.1.3"\n',
            [],
            id="unversioned-packages-in-the-lock-are-skipped",
        ),
        pytest.param(
            'tomli==2.4.1; python_version < "3.11"\n# radon==1.0.0 is commented out\n',
            '[[package]]\nname = "tomli"\nversion = "2.4.1"\n',
            [],
            id="environment-markers-and-comments-are-ignored",
        ),
    ],
)
def test_disagreements_are_reported_per_pin(
    requirements: str, lock: str, expected: list[str]
) -> None:
    assert _disagreements(requirements, lock) == expected
