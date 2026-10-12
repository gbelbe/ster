#!/usr/bin/env python3
"""Whether a change can alter the mutation score, so CI only runs mutmut when it can.

The mutation ratchet judges the functions a change touches in the files mutmut is configured to mutate
(``[tool.mutmut] only_mutate``). A change that touches none of those files, none of the tests selected to kill their
mutants, and not the mutmut configuration cannot move that score, yet a full campaign takes tens of minutes (a new
dependency alone makes mutmut rerun every mutant). This prints ``true`` when the campaign is worth running and
``false`` when it is not; a scheduled or manual run does not ask, it always runs.

Usage:
    python scripts/mutation_scope.py [--base origin/main] [--path .]
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tomllib
from pathlib import Path


def _mutmut_config(text: str) -> dict:
    return tomllib.loads(text).get("tool", {}).get("mutmut", {})


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=root, capture_output=True, text=True, check=True
    ).stdout


def scoped_paths(config: dict) -> set[str]:
    """The files whose change can move the score: the ones mutated and the tests chosen to kill their mutants."""
    selected = [
        a for a in config.get("pytest_add_cli_args_test_selection", []) if a.endswith(".py")
    ]
    return {*config.get("only_mutate", []), *selected}


def changed_files(root: Path, base_ref: str) -> set[str]:
    """The files this change adds, modifies or deletes against *base_ref*."""
    return {
        line
        for line in _git(root, "diff", "--name-only", f"{base_ref}...HEAD").splitlines()
        if line
    }


def campaign_needed(root: Path, base_ref: str) -> bool:
    """True when the change touches a mutated file, a test selected for them, or the mutmut configuration."""
    head = _mutmut_config((root / "pyproject.toml").read_text(encoding="utf-8"))
    try:
        base = _mutmut_config(_git(root, "show", f"{base_ref}:pyproject.toml"))
    except subprocess.CalledProcessError:  # the base has no pyproject: nothing to compare, so run
        return True
    if head != base:
        return True
    return bool(changed_files(root, base_ref) & (scoped_paths(head) | scoped_paths(base)))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="origin/main", help="git ref to compare against")
    parser.add_argument("--path", default=".", type=Path)
    args = parser.parse_args(argv)
    print("true" if campaign_needed(args.path.resolve(), args.base) else "false")
    return 0


if __name__ == "__main__":
    sys.exit(main())
