"""Lint a project: the open files read as one graph, checked against every shapes file of the project.

``runner`` lints one file against the shapes beside it. A project keeps its ontology in several files and its
rules in shapes files anywhere under its folder, so this reads them all together: a rule then applies to the
entities of every opened file, and a rule that applies to none is reported.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from rdflib import Graph
from semanticlint.checks.base import CheckConfig, Severity
from semanticlint.checks.lint.syntax import lint_syntax

from ster.lint_lines import SHAPE_APPLIES, SHAPE_MATCHES_NOTHING
from ster.project import _git_root
from ster.rdf_files import shapes_files_under

from . import runner
from .project_shapes import ShapeUse, targets_in, uses_of


def project_root_of(path: Path) -> Path:
    """The folder a project's shapes files are searched in: the git root, else the folder of *path*."""
    return _git_root(path.parent) or path.parent


def _read_into(graph: Graph, files: Iterable[Path]) -> None:
    for file in files:
        try:
            graph.parse(file)
        except Exception:  # noqa: BLE001, S112  # a file that cannot be read adds nothing; its syntax is reported on its own
            continue


def _issue(severity: str, check_id: str, message: str, subject: str = "") -> dict[str, str]:
    """One report line as plain data, so no caller depends on the semanticlint ``Violation`` type."""
    return {"severity": severity, "check_id": check_id, "message": message, "subject": subject}


def _shape_issue(use: ShapeUse, root: Path) -> dict[str, str]:
    target = use.target
    where = (
        target.file.relative_to(root).as_posix()
        if target.file.is_relative_to(root)
        else str(target.file)
    )
    if use.matches_nothing:
        message = f"{where}: the shape on <{target.target}> matches nothing, no opened file defines that class"
        return _issue(Severity.WARNING.value, SHAPE_MATCHES_NOTHING, message)
    noun = "entity" if use.entities == 1 else "entities"
    return _issue(
        Severity.INFO.value,
        SHAPE_APPLIES,
        f"{where}: <{target.target}> applies to {use.entities} {noun}",
    )


def lint_project(
    path: Path, context: Iterable[Path], shapes_files: list[Path], cfg: CheckConfig
) -> tuple[dict[str, int], list[dict[str, str]]]:
    """``(counts, issues)`` of *path* read together with *context*, checked against *shapes_files*.

    The lines saying what each shape applies to come with the issues but are not counted: they are not problems.
    """
    graph, syntax = lint_syntax(path)
    violations = [v for v in syntax if runner.check_included(v.check_id, cfg)]
    if graph is not None and len(graph) > 0:
        _read_into(graph, context)
        violations.extend(runner.graph_violations(graph, cfg, path, shapes_files))
    counts = {sev.value: 0 for sev in Severity}
    issues = []
    for v in violations:
        counts[v.severity.value] += 1
        issues.append(
            _issue(v.severity.value, v.check_id, v.message, str(v.subject) if v.subject else "")
        )
    if graph is not None:
        root = project_root_of(path)
        targets = [t for f in shapes_files for t in targets_in(f)]
        for use in uses_of(targets, graph):
            issue = _shape_issue(use, root)
            counts[issue["severity"]] += issue["check_id"] == SHAPE_MATCHES_NOTHING
            issues.append(issue)
    return counts, issues


def project_shapes_files(path: Path) -> list[Path]:
    """Every shapes file of the project *path* belongs to."""
    return shapes_files_under(project_root_of(path))
