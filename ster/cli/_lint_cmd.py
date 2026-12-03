"""``ster lint [PATH ...]``: the lint the editor shows, run from the command line, for CI and for scripts."""

from __future__ import annotations

from pathlib import Path

import typer

from ..display import console
from ..rdf_files import is_rdf_file, rdf_files_under
from . import _app, _lint_gate
from ._exit import ExitCode

_SEVERITIES = ("error", "warning", "info")


def _rdf_files_of(path: Path) -> list[Path]:
    """The RDF files *path* names: a folder holds its files, a file is itself when it is RDF, else nothing."""
    if path.is_dir():
        return rdf_files_under(path)
    return [path] if is_rdf_file(path) else []


def files_to_lint(paths: list[Path]) -> list[Path]:
    """The RDF files named by *paths*: a file stands for itself, a folder for every RDF file under it."""
    files: list[Path] = []
    for path in paths:
        files.extend(file for file in _rdf_files_of(path) if file not in files)
    return sorted(files)


@_app.app.command("lint")  # noqa: V103  # typer calls it by name
def cmd_lint(
    paths: list[Path] = typer.Argument(
        None, help="Files or folders to check (default: this folder)."
    ),
    fail_on: str | None = typer.Option(
        None,
        "--fail-on",
        help="Lowest severity that makes the command fail: error, warning or info (default: onto-ci.yml, else error).",
    ),
) -> None:
    """Check ontology files with the lint the editor shows. Exits 1 when a finding reaches --fail-on."""
    if fail_on is not None and fail_on not in _SEVERITIES:
        raise typer.BadParameter(f"--fail-on is one of {', '.join(_SEVERITIES)}.")
    files = files_to_lint(paths or [Path(".")])
    if not files:
        console.print("[yellow]No RDF file to check.[/yellow]")
        raise typer.Exit(ExitCode.USAGE)
    found = _lint_gate.current().commit_check(fail_on, Path.cwd()).run(files)
    if found is None:
        console.print(f"[red]{_lint_gate.NOT_AVAILABLE}[/red]")
        raise typer.Exit(ExitCode.UNEXPECTED)
    found.show()
    if found.blocks():
        raise typer.Exit(ExitCode.PROBLEMS)
