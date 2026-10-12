"""The init-ci and serve commands."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.markup import escape

from ..dependencies import Dependency, first_missing
from ..display import console
from ..project import Project
from . import _app, _mcp_option, _options
from ._exit import ExitCode


@_app.app.command("init-ci")
def cmd_init_ci(
    dest: Path = typer.Argument(Path("."), help="Project root directory (default: current dir)."),
    force: bool = typer.Option(False, "--force", help="Overwrite existing files."),
    config: bool = typer.Option(
        True, "--config/--no-config", help="Also write onto-ci.yml config template."
    ),
) -> None:
    """Scaffold a GitHub Actions CI workflow for this taxonomy/ontology project."""
    from ..init_ci import scaffold

    dest = dest.resolve()
    workflow_written, config_written = scaffold(dest, force=force, include_config=config)
    workflow_rel = Path(".github") / "workflows" / "taxonomy-ci.yml"

    if not workflow_written:
        console.print(f"[yellow]already exists:[/yellow] {workflow_rel}")
        console.print("[dim]Use --force to overwrite.[/dim]")
    else:
        console.print(f"[green]created:[/green] {workflow_rel}")
    if config_written:
        console.print("[green]created:[/green] onto-ci.yml")


# What the graph server is built on: when it cannot import, one of these is missing or broken.
_GRAPH_SERVER = (Dependency("fastapi", "fastapi"), Dependency("uvicorn", "uvicorn"))


def _graph_server_problem(exc: ImportError) -> str:
    """Why the graph server could not start, naming the package and the command that fixes it when one is missing."""
    missing = first_missing(*_GRAPH_SERVER)
    if missing is None:
        return f"The graph server failed to import ({exc}); reinstall ster."
    return missing.missing_message("The graph server")


def _warn_about_other_servers() -> None:
    """Name any other ``ster serve`` already running, and which build it is.

    Reports, deliberately; it does not stop them. Two installs commonly coexist
    — a ``uv tool`` copy and a project venv, the latter often editable and
    tracking whichever branch is checked out — and a server started from one
    keeps serving its own build until stopped. Updating the other install then
    looks like it did nothing, which is doubly confusing because the version
    string *did* change.

    Killing them on launch was the obvious fix and the wrong one: running
    several servers over different ontologies on different ports is a normal
    thing to do, and a new window silently closing the one you were reading is
    worse than the confusion it prevents. Naming them costs a line and leaves
    the choice where it belongs.
    """
    from ..viz_vowl import other_ster_servers  # noqa: PLC0415

    others = other_ster_servers()
    if not others:
        return
    console.print(
        f"[yellow]![/yellow]  {len(others)} other ster server(s) already running. "
        "They keep serving the build they were started from:"
    )
    for pid, command in others:
        console.print(f"     [dim]PID {pid}[/dim]  {command[:96]}")
    console.print("     [dim]Stop them with:[/dim] pkill -f 'ster serve'")


def _claim_serve_port(file: Path, host: str | None, port: int | None) -> None:
    """Refuse to start over a process that holds the port, rather than crash in uvicorn.

    A previous ``ster serve`` is closed only if the reader agrees; one already
    showing this file at this build is simply pointed to; an interactive ster
    session or a foreign process is never closed — the reason is printed and
    the command exits.
    """
    from ..viz_vowl import claim_port
    from ..viz_vowl._claim import BLOCKED, REUSE
    from ._publish import _confirm_replace

    claim = claim_port(file, _confirm_replace, host, port)
    if claim.outcome == REUSE:
        console.print(f"  [green]✓[/green] ster is already serving {file.name} at {claim.url}")
        raise typer.Exit(ExitCode.OK)
    if claim.outcome == BLOCKED:
        _app.err.print(f"[red]Can't start: {claim.message}[/red]")
        raise typer.Exit(ExitCode.UNEXPECTED)


def _require_explicit_context(file: Path, context_files: list[Path] | None) -> None:
    """Reject ambiguous project loads unless serve names the context explicitly."""
    if context_files:
        return
    project = Project.load(file.parent)
    if project is None:
        return
    remembered = project.remembered_context(file)
    candidates = [*project.resolved_files(), *remembered]
    unique = list(dict.fromkeys(path.resolve() for path in candidates))
    if len(unique) <= 1:
        return
    names = ", ".join(str(path) for path in unique)
    raise typer.BadParameter(
        "This project contains multiple ontology files, but no context files were "
        "provided. Choose one writable FILE and pass the others explicitly with "
        f"--context-files/-x. Candidates: {names}"
    )


@_app.app.command("serve")
def cmd_serve(
    file: Path = typer.Argument(..., help="Ontology file (.ttl / .rdf / .jsonld)."),
    host: str | None = typer.Option(None, "--host", help="Bind host."),
    port: int | None = typer.Option(None, "--port", "-p", help="Bind port."),
    context_files: list[Path] | None = _options.context_files(),
    mcp: bool | None = _mcp_option.option(),  # type: ignore[assignment]
) -> None:
    """Start the live graph viewer and ontology REST API.

    The browser view auto-refreshes when the file is edited via the ster CLI.
    API docs are available at http://<host>:<port>/docs.

    ``--context-files`` is the same flag, spelled the same way and meaning the
    same thing, as ``ster edit``: one file is writable and the rest are there to
    be seen. An ontology split across files — a vocabulary beside the data that
    uses it, third-party reference data beside your own — is one graph, and the
    map and relation views are only correct when they can see all of it.
    """
    try:
        from ..api_server import serve
    except ImportError as exc:  # fastapi/uvicorn are core deps — only a broken install lands here
        _app.err.print(f"[red]{escape(_graph_server_problem(exc))}[/red]")
        raise typer.Exit(ExitCode.UNEXPECTED)
    _mcp_option.apply(mcp)
    _warn_about_other_servers()
    _require_explicit_context(file.resolve(), context_files)
    _claim_serve_port(file.resolve(), host, port)
    serve(
        file.resolve(),
        host=host,
        port=port,
        context=[c.resolve() for c in (context_files or [])],
    )
