#!/usr/bin/env python3
"""Does this change touch anything the mutation ratchet scores?  Exit 0 when it does, 1 when it does not.

``mutmut run`` mutates every file listed in ``[tool.mutmut] only_mutate`` and reruns that file's tests for
each mutant: about an hour and a half on a clean checkout. ``check_mutation_ratchet.py`` then scores only the
functions a diff touches, so a diff that touches none of those files leaves the ratchet nothing to score and
the run would be wasted. ``scripts/ci.sh`` asks this first.

It answers "needed" whenever it cannot tell: the mutation settings or the ratchet itself changed, git fails,
or ``only_mutate`` is absent and a Python file under ``source_paths`` changed.

    python scripts/mutation_needed.py [--base origin/main]
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tomllib
from collections.abc import Iterable, Sequence
from pathlib import Path

# The ratchet decides how a result is read, so a change to it is never skippable. ``pyproject.toml`` is: only its
# ``[tool.mutmut]`` table decides what is mutated, and ``main`` compares that table with the base's.
RATCHET: str = "scripts/check_mutation_ratchet.py"
PYPROJECT: str = "pyproject.toml"


def needed(
    changed: Iterable[str],
    only_mutate: Sequence[str] | None,
    source_paths: Sequence[str],
    *,
    settings_changed: bool = False,
) -> bool:
    """True when a changed file is mutated, the ratchet changed, or the mutation settings did."""
    files = list(changed)
    if settings_changed or RATCHET in files:
        return True
    if only_mutate is not None:
        return bool(set(only_mutate).intersection(files))
    roots = tuple(f"{root.rstrip('/')}/" for root in source_paths)
    return any(name.endswith(".py") and name.startswith(roots) for name in files)


def mutmut_table(text: str) -> dict:
    """The ``[tool.mutmut]`` table of a pyproject's *text* (empty when it has none)."""
    return tomllib.loads(text).get("tool", {}).get("mutmut", {})


def mutmut_settings(pyproject: Path) -> tuple[list[str] | None, list[str]]:
    """``(only_mutate or None, source_paths)`` from ``[tool.mutmut]``."""
    table = mutmut_table(pyproject.read_text(encoding="utf-8"))
    return table.get("only_mutate"), table.get("source_paths", ["."])


def settings_changed(base: str, pyproject: Path) -> bool:
    """True when ``[tool.mutmut]`` differs from *base*'s, or *base*'s cannot be read."""
    done = subprocess.run(
        ["git", "show", f"{base}:{PYPROJECT}"], capture_output=True, text=True, check=False
    )
    if done.returncode != 0:
        return True
    return mutmut_table(done.stdout) != mutmut_table(pyproject.read_text(encoding="utf-8"))


def changed_files(base: str) -> list[str] | None:
    """The files that differ from *base* (working tree included), or None when git cannot say."""
    done = subprocess.run(
        ["git", "diff", "--name-only", base], capture_output=True, text=True, check=False
    )
    return done.stdout.split() if done.returncode == 0 else None


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="origin/main")
    parser.add_argument("--pyproject", type=Path, default=Path("pyproject.toml"))
    args = parser.parse_args(argv)
    changed = changed_files(args.base)
    if changed is None:
        print("mutation run needed: git could not list the changed files")
        return 0
    only_mutate, source_paths = mutmut_settings(args.pyproject)
    moved = PYPROJECT in changed and settings_changed(args.base, args.pyproject)
    if needed(changed, only_mutate, source_paths, settings_changed=moved):
        print("mutation run needed: the change touches a mutated file or the mutation settings")
        return 0
    print("mutation run skipped: the change touches no file mutmut mutates")
    return 1


if __name__ == "__main__":
    sys.exit(main())
