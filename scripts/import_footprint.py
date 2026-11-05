#!/usr/bin/env python3
"""How isolated the tests can be: the import tangle of ster, and how far each test file reaches.

    python scripts/import_footprint.py [--json]
    python scripts/import_footprint.py select --base <ref> [--json]

Two numbers say how much a change can touch.

* **The largest cycle group**: modules that import each other, directly or not. A change to one can
  affect all the others, so none of them can be tested, or left untested, on its own. Imports made
  inside functions count (they run), and so does importing a package's ``__init__``.
* **The reach of a test file**: every ster module it can load, through its own imports and through
  its conftest: the nearest one above it, so a brick's folder with a conftest of its own does not take
  the ones above. A test that reaches all of ster can be affected by
  any change in it.

Static analysis only: an import found in the source counts, whether or not a run takes that branch.
That makes the numbers an upper bound, the safe side for deciding what a change may skip.

``select`` turns the same graph into an answer to "which tests can this change break?": the test files
that can load a changed module, the tests a changed test or conftest is, a feature file's step
definitions. A module that is deleted selects the tests that load a module still writing its name. A file of
the JavaScript and CI tooling selects the tests that name it, and a file of ``agent-app/`` selects that
folder's tests and those that name it. A script under ``scripts/`` selects the tests that name it or a script that imports it; a
non-Python file beside a package's modules (a vendored script, a stylesheet, a page) selects the tests that load
that package or name the file. A change it cannot place (a dependency pin, a shell script, a deleted module)
selects every test: ``ALL``. It never selects fewer tests than a change can affect, only more.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import statistics
import subprocess
import sys
import tomllib
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

PYPROJECT = "pyproject.toml"
AGENT_APP = "agent-app"  # a package of its own, with a folder of tests that is not part of tests/
AGENT_TESTS = f"{AGENT_APP}/tests"
NAMED_FILES = (  # tooling that only a test which writes its name can break
    "package.json",
    "package-lock.json",
    "eslint.config.js",
    ".nvmrc",
    "sonar-project.properties",
    "scripts/ci.sh",
    "scripts/local-craft-gate.sh",
)
CONTRACTS = "tool.importlinter"  # run by lint-imports, not by a test: a change confined to it breaks only what names it
PACKAGE = "ster"
TESTS = "tests"
TEST_PREFIX = "test_"  # a test file's name starts with it
CONFTEST = ".conftest"
STANDS_ALONE = 100  # modules: a test file reaching no more than this can be run with its own brick
LAYOUT = "tests.layout"  # the guard on where test files may be: it runs whenever a test file comes or goes
SCRIPTS = "scripts"  # tooling run by hand and by CI, loaded by bare name: only the tests that name one can break
INERT_PREFIXES = (
    "docs/",
    ".github/",
    ".claude/",
)  # no code: a test is selected only if it names the file
ALL = None  # a selection that cannot be narrowed: every test

Graph = dict[str, set[str]]


def module_name(path: Path) -> str:
    dotted = ".".join(path.with_suffix("").parts)
    return dotted.removesuffix(".__init__")


def find_modules(root: Path) -> dict[str, Path]:
    """Every module under ster/ and tests/, by dotted name."""
    found: dict[str, Path] = {}
    for top in (PACKAGE, TESTS):
        for path in sorted((root / top).rglob("*.py")):
            found[module_name(path.relative_to(root))] = path
    return found


def resolve(dotted: str, known: dict[str, Path]) -> str | None:
    """The longest known module that *dotted* names or sits inside."""
    while dotted and dotted not in known:
        dotted = dotted.rpartition(".")[0]
    return dotted or None


def imported_names(tree: ast.AST, package: str) -> list[str]:
    """The dotted names a module imports, each ``from x import y`` as both ``x`` and ``x.y``."""
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = _absolute_base(node, package)
            names += [base] + [f"{base}.{alias.name}" for alias in node.names]
    return names


def _absolute_base(node: ast.ImportFrom, package: str) -> str:
    base = node.module or ""
    if not node.level:
        return base
    parts = package.split(".")
    kept = parts[: len(parts) - node.level + 1]
    return ".".join([*kept, base] if base else kept)


def with_parents(name: str, known: dict[str, Path]) -> list[str]:
    """*name* and the packages above it: importing a module runs their ``__init__`` first."""
    parts = name.split(".")
    chain = [".".join(parts[: i + 1]) for i in range(len(parts))]
    return [part for part in chain if part in known]


def build_graph(known: dict[str, Path]) -> Graph:
    graph: Graph = {name: set() for name in known}
    for name, path in known.items():
        package = name if path.name == "__init__.py" else name.rpartition(".")[0]
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for dotted in imported_names(tree, package):
            target = resolve(dotted, known)
            if target is not None:
                graph[name].update(with_parents(target, known) or [target])
        graph[name].discard(name)
    return graph


def reach(graph: Graph, starts: list[str]) -> set[str]:
    """Every module that *starts* can load, themselves included."""
    seen, pending = set(starts), list(starts)
    while pending:
        for target in graph[pending.pop()]:
            if target not in seen:
                seen.add(target)
                pending.append(target)
    return seen


def _finish_order(graph: Graph) -> list[str]:
    """Modules in the order a depth-first walk finishes them (iterative)."""
    seen: set[str] = set()
    order: list[str] = []
    for start in graph:
        if start in seen:
            continue
        seen.add(start)
        stack = [(start, iter(sorted(graph[start])))]
        while stack:
            node, targets = stack[-1]
            nxt = next((t for t in targets if t not in seen), None)
            if nxt is None:
                order.append(node)
                stack.pop()
            else:
                seen.add(nxt)
                stack.append((nxt, iter(sorted(graph[nxt]))))
    return order


def cycle_groups(graph: Graph) -> list[set[str]]:
    """The groups of modules that all reach each other, the largest first (Kosaraju)."""
    reverse: Graph = defaultdict(set)
    for source, targets in graph.items():
        for target in targets:
            reverse[target].add(source)
    groups: list[set[str]] = []
    assigned: set[str] = set()
    for start in reversed(_finish_order(graph)):
        if start in assigned:
            continue
        group = reach_in(reverse, start) - assigned
        assigned |= group
        groups.append(group)
    return sorted(groups, key=len, reverse=True)


def reach_in(graph: dict[str, set[str]], start: str) -> set[str]:
    seen, pending = {start}, [start]
    while pending:
        for target in graph.get(pending.pop(), ()):
            if target not in seen:
                seen.add(target)
                pending.append(target)
    return seen


def test_modules(known: dict[str, Path]) -> list[str]:
    """The test files under tests/."""
    return [n for n, p in known.items() if p.name.startswith(TEST_PREFIX) and n.startswith(TESTS)]


def _conftests(graph: Graph) -> list[str]:
    """Every conftest module under tests/."""
    return [name for name in graph if name.startswith(f"{TESTS}.") and name.endswith(CONFTEST)]


def conftest_of(test: str, graph: Graph) -> str | None:
    """The conftest a test runs under: the nearest one above it.

    A brick's folder with a conftest of its own is run alone (``--confcutdir`` at the folder), so it
    does not take the root ``tests/conftest.py`` with it.
    """
    package = test.rpartition(".")[0]
    while package:
        if f"{package}{CONFTEST}" in graph:
            return f"{package}{CONFTEST}"
        package = package.rpartition(".")[0]
    return None


def _reach_sizes(
    graph: Graph, tests: list[str], in_ster: set[str], with_conftest: bool
) -> list[int]:
    """How many ster modules each test file reaches, with what its conftest loads if asked; smallest first."""
    sizes = []
    for test in tests:
        conftest = conftest_of(test, graph) if with_conftest else None
        starts = [test] + ([conftest] if conftest else [])
        sizes.append(len(reach(graph, starts) & in_ster))
    return sorted(sizes)


def _median(sizes: list[int]) -> int:
    return int(statistics.median(sizes)) if sizes else 0


def summarize(root: Path) -> dict:
    known = find_modules(root)
    graph = build_graph(known)
    ster_modules = [name for name in known if name.split(".")[0] == PACKAGE]
    in_ster = set(ster_modules)
    conftest_reach = max((len(reach(graph, [c]) & in_ster) for c in _conftests(graph)), default=0)
    tests = test_modules(known)
    reaches = _reach_sizes(graph, tests, in_ster, with_conftest=True)
    own = _reach_sizes(graph, tests, in_ster, with_conftest=False)  # without what conftest loads
    groups = [g & in_ster for g in cycle_groups({n: graph[n] & in_ster for n in ster_modules})]
    return {
        "ster_modules": len(ster_modules),
        "largest_cycle_group": len(groups[0]) if groups else 0,
        "conftest_reach": conftest_reach,
        "test_files": len(tests),
        "test_reach_median": _median(reaches),
        "test_reach_max": reaches[-1] if reaches else 0,
        "test_own_reach_median": _median(own),
        "tests_standing_alone": sum(1 for n in own if n <= STANDS_ALONE),
        "tests_run_alone": sum(1 for n in reaches if n <= STANDS_ALONE),
    }


def render(summary: dict) -> str:
    return "\n".join(
        [
            f"ster modules ................ {summary['ster_modules']}",
            f"largest cycle group ......... {summary['largest_cycle_group']}",
            f"reach of the largest conftest {summary['conftest_reach']}",
            f"test files .................. {summary['test_files']}",
            f"reach of a test file ........ median {summary['test_reach_median']}, "
            f"max {summary['test_reach_max']}",
            f"reach without conftest ..... median {summary['test_own_reach_median']}; "
            f"{summary['tests_standing_alone']} test files stand alone (at most {STANDS_ALONE} modules)",
            f"reach with its conftest ..... {summary['tests_run_alone']} test files run with at most "
            f"{STANDS_ALONE} modules",
        ]
    )


Change = tuple[str, str]  # (A, M or D, path); a rename is a D and an A


def parse_changes(name_status: str, untracked: str) -> list[Change]:
    """The changes in ``git diff --name-status -M`` and the untracked files, a rename as a D and an A."""
    changes: list[Change] = []
    for line in name_status.splitlines():
        status, *paths = line.split("\t")
        if status[0] == "R":
            changes += [("D", paths[0]), ("A", paths[1])]
        else:
            changes.append(("A" if status[0] == "C" else status[0], paths[-1]))
    return changes + [("A", path) for path in untracked.splitlines()]


def conftests_above(test: str, graph: Graph) -> list[str]:
    """Every conftest pytest loads for *test* when run from the repository root: all those above it."""
    found, package = [], test.rpartition(".")[0]
    while package:
        if f"{package}{CONFTEST}" in graph:
            found.append(f"{package}{CONFTEST}")
        package = package.rpartition(".")[0]
    return found


def feature_needles(path: str) -> set[str]:
    """What a step file writes to bind a feature: its file name, or its folder under ``features/``."""
    posix = PurePosixPath(path)
    return {posix.name, f"{posix.parent.name}/{posix.name}", f"features/{posix.parent.name}"}


@dataclass
class Tree:
    """The tests of a checkout: what each can load, and what each one's source says."""

    root: Path
    known: dict[str, Path]
    reaches: dict[str, set[str]]  # test module -> every module it can load, its conftests included
    sources: dict[str, str]  # test module -> its source
    base: str | None = None  # the ref the changes are measured from, when a file's content matters

    @classmethod
    def load(cls, root: Path, base: str | None = None) -> Tree:
        known = find_modules(root)
        graph = build_graph(known)
        tests = test_modules(known)
        reaches = {t: reach(graph, [t, *conftests_above(t, graph)]) for t in tests}
        sources = {t: known[t].read_text(encoding="utf-8") for t in tests}
        return cls(root, known, reaches, sources, base)

    def naming(self, module: str) -> set[str]:
        """The tests that write the name of the (deleted) *module*, or load a module that does."""
        word = re.compile(rf"\b{re.escape(module.rpartition('.')[2])}\b")
        writers = {
            name
            for name, path in self.known.items()
            if word.search(path.read_text(encoding="utf-8"))
        }
        return {test for test, loaded in self.reaches.items() if writers & loaded}

    def contracts_only(self) -> bool:
        """True when pyproject.toml differs from the base in the import contracts alone."""
        if self.base is None:
            return False
        try:
            before = tomllib.loads(git(self.root, "show", f"{self.base}:{PYPROJECT}"))
        except SystemExit:  # the file is new: nothing says its change is confined to the contracts
            return False
        after = tomllib.loads((self.root / PYPROJECT).read_text(encoding="utf-8"))
        return all(key.startswith(CONTRACTS) for key in changed_keys(before, after))

    def reaching(self, module: str) -> set[str]:
        return {test for test, loaded in self.reaches.items() if module in loaded}

    def under(self, package: str) -> set[str]:
        return {test for test in self.reaches if test.startswith(f"{package}.")}

    def mentioning(self, needles: set[str]) -> set[str]:
        return {t for t, text in self.sources.items() if any(needle in text for needle in needles)}


def _test_code_changed(status: str, path: str, tree: Tree) -> set[str] | None:
    """A ``.py`` file under tests/: itself if it is a test, what it configures or what imports it."""
    name = module_name(Path(path))
    picked = tree.under(LAYOUT) if status != "M" else set()
    if path.endswith("conftest.py"):
        return picked | tree.under(name.rpartition(".")[0])
    if Path(path).name.startswith(TEST_PREFIX):
        return picked | ({name} & set(tree.reaches))
    return picked | (tree.naming(name) if status == "D" else tree.reaching(name))


def changed_keys(before: dict, after: dict, prefix: str = "") -> list[str]:
    """The dotted names of the TOML values that differ, a table descended into until a value is not one."""
    found: list[str] = []
    for key in before.keys() | after.keys():
        old, new = before.get(key), after.get(key)
        if old == new:
            continue
        if isinstance(old, dict) and isinstance(new, dict):
            found += changed_keys(old, new, f"{prefix}{key}.")
        else:
            found.append(f"{prefix}{key}")
    return found


def script_needles(path: str, root: Path) -> set[str]:
    """The names that point at the script at *path*: its own, and those of every script that imports it."""
    scripts = {
        file.stem: file.read_text(encoding="utf-8") for file in (root / SCRIPTS).glob("*.py")
    }
    named = {PurePosixPath(path).stem}
    while (
        grown := {
            stem
            for stem, text in scripts.items()
            if any(re.search(rf"\b{n}\b", text) for n in named)
        }
        - named
    ):
        named |= grown
    return named


def package_of(path: str, tree: Tree) -> str | None:
    """The innermost package of ster that holds the folder of *path*, None when that is not a package."""
    folder = PurePosixPath(path).parent
    while folder.parts:
        dotted = ".".join(folder.parts)
        if dotted in tree.known:
            return dotted
        folder = folder.parent
    return None


def _file_beside_modules(path: str, tree: Tree) -> set[str] | None:
    """The tests a non-Python file of ster/ can affect: those that load its package or write its name."""
    package = package_of(path, tree)
    named = tree.mentioning({PurePosixPath(path).name})
    return ALL if package is None else tree.reaching(package) | named


def tests_for(change: Change, tree: Tree) -> set[str] | None:
    """The test modules one change can affect; ``ALL`` when it cannot be placed."""
    status, path = change
    if path.endswith(".py") and path.startswith(f"{TESTS}/"):
        return _test_code_changed(status, path, tree)
    if path.endswith(".py") and path.startswith(f"{PACKAGE}/"):
        name = module_name(Path(path))
        return tree.naming(name) if status == "D" else tree.reaching(name)
    if path.endswith(".feature"):
        return tree.mentioning(feature_needles(path)) or ALL
    if path.startswith(INERT_PREFIXES) or path.endswith(".md"):
        return tree.mentioning({path, PurePosixPath(path).name})
    if path == PYPROJECT and tree.contracts_only():
        return tree.mentioning({"importlinter", "import-linter"})
    if path.endswith(".py") and path.startswith(f"{SCRIPTS}/"):
        return tree.mentioning(script_needles(path, tree.root))
    if path in NAMED_FILES:
        return tree.mentioning({path, PurePosixPath(path).name})
    if path.startswith(f"{AGENT_APP}/"):
        return {AGENT_TESTS} | tree.mentioning({path, PurePosixPath(path).name})
    if path.startswith(f"{PACKAGE}/"):
        return _file_beside_modules(path, tree)
    return ALL


def select(changes: list[Change], tree: Tree) -> list[str] | None:
    """The test files these changes can affect, sorted; ``ALL`` as soon as one change cannot be placed."""
    picked: set[str] = set()
    for change in changes:
        placed = tests_for(change, tree)
        if placed is ALL:
            return ALL
        picked |= placed
    return sorted(
        tree.known[test].relative_to(tree.root).as_posix() if test in tree.known else test
        for test in picked
    )


def git(root: Path, *args: str, stdin: str | None = None) -> str:
    """stdout of ``git <args>`` run in *root*; a failure stops with git's message."""
    proc = subprocess.run(
        ["git", "-c", "core.quotepath=false", *args],
        cwd=root,
        input=stdin,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed:\n{proc.stderr}")
    return proc.stdout


def select_main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="import_footprint.py select", description=select.__doc__)
    parser.add_argument("--base", required=True, help="the ref this branch diverged from")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--json", action="store_true", help='print {"all": bool, "tests": [...]}')
    args = parser.parse_args(argv)
    diff = git(args.root, "diff", "--name-status", "-M", "--no-color", args.base)
    untracked = git(args.root, "ls-files", "--others", "--exclude-standard")
    tests = select(parse_changes(diff, untracked), Tree.load(args.root, args.base))
    if args.json:
        print(json.dumps({"all": tests is ALL, "tests": tests or []}))
    elif tests is ALL or tests:
        print("ALL" if tests is ALL else "\n".join(tests))
    return 0


def footprint_main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--json", action="store_true", help="print the numbers as JSON")
    args = parser.parse_args(argv)
    summary = summarize(args.root)
    print(json.dumps(summary) if args.json else render(summary))
    return 0


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    return select_main(args[1:]) if args[:1] == ["select"] else footprint_main(args)


if __name__ == "__main__":
    sys.exit(main())
