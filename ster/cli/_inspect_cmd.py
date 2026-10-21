"""``ster inspect URL``: ask a SPARQL endpoint about itself, and read none of it."""

from __future__ import annotations

import typer

from . import _app, _endpoint, _options


@_app.app.command("inspect")  # noqa: V103 - typer calls it by name
def cmd_inspect(
    url: str = typer.Argument(..., metavar="URL", help="The SPARQL endpoint to ask."),
    graph: str | None = _options.endpoint_graph(),
    query: str | None = _options.endpoint_query(),
    header: list[str] | None = _options.endpoint_header(),
    timeout: float | None = _options.endpoint_timeout(),
    user: str | None = _options.endpoint_user(),
    password_stdin: bool = _options.endpoint_password_stdin(),
) -> None:
    """Say how many triples a SPARQL endpoint holds, its named graphs, and what reading it would cost.

    Time and memory are estimated next to the memory this machine has to spare. Nothing is read:
    follow with ``ster show --endpoint URL --limit N`` to open what fits.
    """
    source = _endpoint.build_source(url, graph, query, None, header, timeout)
    source = _endpoint.with_login(source, user, password_stdin=password_stdin)
    _endpoint.inspect_endpoint(source)
