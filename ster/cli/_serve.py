"""The init-ci and serve commands."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import cast

import typer
from rich.markup import escape

from ..dependencies import Dependency, first_missing
from ..display import console
from ..project import Project
from ..session_files import SessionFiles, opening
from ..sparql_endpoint import EndpointError, EndpointSource, NotRdfError
from . import _app, _endpoint, _mcp_option, _options
from ._exit import ExitCode
from ._folder_arg import files_of_folder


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


def _claim_serve_port(file: Path | None, host: str | None, port: int | None) -> None:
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
        served = file.name if file else "that endpoint"
        console.print(f"  [green]✓[/green] ster is already serving {served} at {claim.url}")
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
    remembered = project.remembered_beside(file)
    candidates = [*project.resolved_files(), *remembered]
    unique = list(dict.fromkeys(path.resolve() for path in candidates))
    if len(unique) <= 1:
        return
    names = ", ".join(str(path) for path in unique)
    raise typer.BadParameter(
        "This project contains multiple ontology files, but no context files were "
        "provided. Serve the folder to open them all, or choose one FILE and pass the "
        f"others explicitly with --context-files/-x. Candidates: {names}"
    )


def _files_to_serve(
    file: Path, context_files: list[Path] | None, unlock: list[Path] | None
) -> SessionFiles:
    """The files ``ster serve`` starts with: a folder opened whole, or FILE with the context it was given."""
    if file.is_dir():
        return files_of_folder(file, context_files)
    _require_explicit_context(file, context_files)
    return opening(file, [c.resolve() for c in (context_files or [])], unlock)


def _require_unlock_in_context(context_files: list[Path] | None, unlock: list[Path] | None) -> None:
    """A file can only be unlocked if it is also read beside FILE."""
    beside = {path.resolve() for path in (context_files or [])}
    stray = [str(path) for path in (unlock or []) if path.resolve() not in beside]
    if stray:
        raise typer.BadParameter(
            f"--unlock names {', '.join(stray)}, which is not among the --context-files."
        )


@_app.app.command("serve")
def cmd_serve(  # noqa: PLR0913  # the CLI's own options, passed through
    file: Path | None = typer.Argument(
        None,
        help="Ontology file (.ttl / .rdf / .jsonld), a folder of them, or use --endpoint.",
    ),
    host: str | None = typer.Option(None, "--host", help="Bind host."),
    port: int | None = typer.Option(None, "--port", "-p", help="Bind port."),
    context_files: list[Path] | None = _options.context_files(),
    unlock: list[Path] | None = _options.unlock_files(),
    mcp: bool | None = _mcp_option.option(),  # type: ignore[assignment]
    endpoint: str | None = _options.endpoint(),
    header: list[str] | None = _options.endpoint_header(),
    timeout: float | None = _options.endpoint_timeout(),
    user: str | None = _options.endpoint_user(),
    password_stdin: bool = _options.endpoint_password_stdin(),
) -> None:
    """Start the live graph viewer and ontology REST API, with the MCP server.

    Serves FILE, a folder (every RDF file under it, as one graph), or a SPARQL endpoint with ``--endpoint URL``: an endpoint is kept live (nothing is copied, an
    agent's queries go to it) and cannot be edited from here.

    The browser view auto-refreshes when the file is edited via the ster CLI.
    API docs are available at http://<host>:<port>/docs.

    ``--context-files`` is the same flag, spelled the same way and meaning the
    same thing, as ``ster edit``: one file is writable and the rest are there to
    be seen. An ontology split across files — a vocabulary beside the data that
    uses it, third-party reference data beside your own — is one graph, and the
    map and relation views are only correct when they can see all of it.
    """
    try:
        from ..api_server import serve, serve_endpoint
    except ImportError as exc:  # fastapi/uvicorn are core deps — only a broken install lands here
        _app.err.print(f"[red]{escape(_graph_server_problem(exc))}[/red]")
        raise typer.Exit(ExitCode.UNEXPECTED)
    _mcp_option.apply(mcp)
    _require_unlock_in_context(context_files, unlock)
    if endpoint is not None:
        source = _live_source(file, context_files, endpoint, header, timeout)
        source = _endpoint.with_login(source, user, password_stdin=password_stdin)
        _warn_about_other_servers()
        _claim_serve_port(None, host, port)
        _run_endpoint(serve_endpoint, source, host, port)
        return
    if file is None:
        raise typer.BadParameter("Give a FILE, or --endpoint URL.")
    _warn_about_other_servers()
    files = _files_to_serve(file.resolve(), context_files, unlock)
    _claim_serve_port(files.first, host, port)
    serve(
        files.first,
        host=host,
        port=port,
        context=list(files.context),
        unlock=list(files.unlocked),
    )


def _live_source(
    file: Path | None,
    context_files: list[Path] | None,
    endpoint: str,
    header: list[str] | None,
    timeout: float | None,
) -> EndpointSource:
    """The endpoint to serve, kept live; a FILE or context files alongside it are a usage error."""
    if file is not None:
        raise typer.BadParameter("Give a FILE or --endpoint, not both.")
    if context_files:
        raise typer.BadParameter(
            "--context-files needs a FILE: an endpoint has no files to add to."
        )
    source = _endpoint.build_source(endpoint, None, None, None, header, timeout)
    return cast(EndpointSource, replace(source, live=True))


def _run_endpoint(
    serve_endpoint, source: EndpointSource, host: str | None, port: int | None
) -> None:
    """Serve *source*; an endpoint that cannot be read stops here with the reason and the matching exit code."""
    try:
        serve_endpoint(source, host=host, port=port)
    except EndpointError as exc:
        _app.err.print(f"[red]{escape(str(exc))}[/red]")
        raise typer.Exit(
            ExitCode.INVALID_RDF if isinstance(exc, NotRdfError) else ExitCode.FILE
        ) from None
