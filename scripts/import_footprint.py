#!/usr/bin/env python3
"""How isolated the tests can be: the import tangle of ster, and how far each test file reaches.

    python scripts/import_footprint.py [--json]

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
"""

from __future__ import annotations

import argparse
import ast
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

PACKAGE = "ster"
TESTS = "tests"
CONFTEST = ".conftest"
STANDS_ALONE = 100  # modules: a test file reaching no more than this can be run with its own brick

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
    tests = [n for n, p in known.items() if p.name.startswith("test_") and n.startswith(TESTS)]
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--json", action="store_true", help="print the numbers as JSON")
    args = parser.parse_args(argv)
    summary = summarize(args.root)
    print(json.dumps(summary) if args.json else render(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
