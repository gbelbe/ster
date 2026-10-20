"""The ``ster viz`` commands."""

from __future__ import annotations

from pathlib import Path

import typer

from ..display import console
from ..viz_kit import scaffold
from . import _app

viz_app = typer.Typer(help="Write and check viz tools.", no_args_is_help=True)
_app.app.add_typer(viz_app, name="viz")


@viz_app.command("new")  # noqa: V103  # typer calls it for `ster viz new`
def cmd_viz_new(
    name: str = typer.Argument(..., help="The tool's name: lower-case words joined by '-'."),
    directory: Path = typer.Option(Path(), "--dir", help="Where to create the tool's folder."),
) -> None:
    """Write a viz tool that already passes the conformance suite."""
    try:
        folder = scaffold.create(name, directory)
    except (ValueError, FileExistsError) as error:
        console.print(f"[red]{error}[/red]")
        raise typer.Exit(1) from error
    console.print(f"[green]Created[/green] {folder}")
    console.print(f"Next: cd {folder} && pip install -e . && pytest")
