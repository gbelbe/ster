"""``ster show --endpoint`` and the home-menu entry: open a SPARQL endpoint, read-only."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import typer

from .. import ask
from .. import endpoint_credentials as credentials
from ..display import console
from ..endpoint_probe import EndpointInfo, available_memory, check_connection, probe
from ..sparql_endpoint import (
    DEFAULT_TIMEOUT,
    EndpointError,
    EndpointSource,
    NotRdfError,
    display_url,
    endpoint_history,
    load,
    save_limit,
    saved_copy,
    saved_limit,
)
from . import _app
from ._endpoint_plan import (
    choose_limit,
    choose_live,
    choose_saved,
    connection_line,
    ensure_fits,
    expected_triples,
    graph_scope,
    inspect,
    summary,
)
from ._exit import ExitCode
from ._login import LoginError, resolve_login

_LIT_RED_CLOSE = "[/red]"
_SOURCES = ("default", "graph", "query")


def parse_headers(raw: list[str] | None) -> tuple[tuple[str, str], ...]:
    """``["Name: value", …]`` as header pairs; a malformed one is a usage error."""
    pairs = []
    for item in raw or []:
        name, sep, value = item.partition(":")
        if not sep or not name.strip():
            raise EndpointError(f"A header must look like 'Name: value', not {item!r}.")
        pairs.append((name.strip(), value.strip()))
    return tuple(pairs)


def query_text(arg: str | None) -> str | None:
    """*arg* as a query: the contents of that file when it names one, else the text itself."""
    if arg is None:
        return None
    path = Path(arg)
    try:
        if path.is_file():
            return path.read_text(encoding="utf-8")
    except OSError:
        pass
    return arg


def build_source(  # noqa: PLR0913  # one parameter per endpoint option the commands take
    url: str,
    graph: str | None,
    query: str | None,
    limit: int | None,
    headers: list[str] | None,
    timeout: float | None = None,
) -> EndpointSource:
    """The :class:`EndpointSource` for these options; invalid ones exit with a usage error."""
    try:
        return EndpointSource(
            url,
            graph=graph,
            query=query_text(query),
            limit=limit if limit is not None else saved_limit(),
            headers=parse_headers(headers),
            timeout=timeout if timeout is not None else DEFAULT_TIMEOUT,
        )
    except EndpointError as exc:
        _app.err.print(f"[red]{exc}{_LIT_RED_CLOSE}")
        raise typer.Exit(ExitCode.USAGE) from None


def with_login(  # noqa: V103  # the commands reach it as _endpoint.with_login
    source: EndpointSource, user: str | None, *, password_stdin: bool
) -> EndpointSource:
    """*source* signed in as ``--user`` asks, or as ster remembered; a login that cannot be had is a usage error."""
    try:
        login, password = resolve_login(source.shown, user, password_stdin=password_stdin)
    except LoginError as exc:
        _app.err.print(f"[red]{exc}{_LIT_RED_CLOSE}")
        raise typer.Exit(ExitCode.USAGE) from None
    return cast(EndpointSource, replace(source, login=login, password=password))


def show(
    source: EndpointSource, lang: str, *, plain: bool, handles: bool, concept: str | None
) -> None:
    """Open *source* in the browser, or print it (``--plain`` / ``--handles``) and exit."""
    try:
        ensure_fits(source)
    except EndpointError as exc:
        _app.err.print(f"[red]{exc}{_LIT_RED_CLOSE}")
        raise typer.Exit(ExitCode.USAGE) from None
    if plain or handles:
        _print_snapshot(source, lang, handles=handles, concept=concept)
        return
    from ._viewer import _is_interactive_terminal

    if not _is_interactive_terminal():
        _app.err.print(
            "[red]The viewer needs an interactive terminal.[/red] "
            "Use --plain to print the tree instead."
        )
        raise SystemExit(ExitCode.USAGE)
    from ..tui._launch import launch_endpoint

    launch_endpoint(source, lang=lang)


def _print_snapshot(
    source: EndpointSource, lang: str, *, handles: bool, concept: str | None
) -> None:
    from ..display import render_handle_list, render_tree

    try:
        with console.status(f"Fetching from {source.shown}…"):
            snapshot = load(source)
    except EndpointError as exc:
        _app.err.print(f"[red]{exc}{_LIT_RED_CLOSE}")
        # Not-RDF is the answer's fault (4, like a bad file); the rest is reachability (3).
        raise typer.Exit(
            ExitCode.INVALID_RDF if isinstance(exc, NotRdfError) else ExitCode.FILE
        ) from None
    if snapshot.empty:
        _app.err.print("[yellow]The endpoint answered, but with no triples.[/yellow]")
    if snapshot.truncated:
        _app.err.print(
            f"[yellow]Row limit ({source.limit:,}) reached; the data is cut short. "
            "Raise it with --limit.[/yellow]"
        )
    if handles:
        console.print(render_handle_list(snapshot.taxonomy, lang))
    elif concept:
        console.print(render_tree(snapshot.taxonomy, root_handle=concept, lang=lang))
    else:
        console.print(render_tree(snapshot.taxonomy, lang=lang))


def choose_endpoint(history: list[str], prompt: Callable[..., str] | None = None) -> str:
    """The endpoint URL: a number picks one that loaded before, anything else is the address typed.

    Enter takes the most recent one, so reopening the same endpoint is a keystroke.
    """
    prompt = prompt or ask.text  # looked up now, not at import, so a stand-in for ask.text is seen
    if not history:
        return prompt("Endpoint URL").strip()
    console.print("[dim]Endpoints that loaded before:[/dim]")
    for number, url in enumerate(history, 1):
        console.print(f"  [cyan]{number}[/cyan]  {url}")
    reply = prompt(
        "Endpoint URL, or the number of one above", default=history[0], show_default=False
    ).strip()
    if reply.isdecimal() and 1 <= int(reply) <= len(history):
        return history[int(reply) - 1]
    return reply


def ask_login(url: str, prompt: Callable[..., str] | None = None) -> tuple[str | None, str]:
    """The (login, password) to use for *url*; ``(None, "")`` for none.

    What was remembered for this endpoint is offered: Enter keeps the login and its password,
    a different login asks for its own password, and the password is never shown.
    """
    prompt = prompt or ask.text
    remembered = credentials.saved(display_url(url))
    login = prompt(
        "Login (blank for none)",
        default=remembered[0] if remembered else "",
        show_default=bool(remembered),
    ).strip()
    if not login:
        return None, ""
    if remembered and login == remembered[0]:
        return login, remembered[1]
    return login, prompt("Password", password=True, default="")


def _signed_in(source: EndpointSource, like: EndpointSource) -> EndpointSource:
    """*source* with the login and password *like* was opened with.

    Built with the constructor, which checks the fields as ``dataclasses.replace`` does, but which static
    analysis types as the class itself and not as a bare ``DataclassInstance``.
    """
    return EndpointSource(**{**vars(source), "login": like.login, "password": like.password})


def _changed(source: EndpointSource, **changes: Any) -> EndpointSource:
    """*source* with *changes*, typed as what it is: ``dataclasses.replace`` is not, for the checkers that read this."""
    return cast(EndpointSource, replace(source, **changes))


def run_endpoint_interactive() -> None:  # pragma: no cover - interactive tty
    """The home-menu flow: ask for the endpoint, check the connection, then live or a copy (and how much)."""
    console.print("\n[bold]Open a SPARQL endpoint[/bold] [dim](read-only)[/dim]\n")
    try:
        url = choose_endpoint(endpoint_history())
        login, password = ask_login(url)
        header = ask.text("Header, e.g. 'Authorization: Bearer …' (blank for none)", default="")
        headers = [header] if header.strip() else None
        probed = _changed(
            build_source(url, None, None, saved_limit(), headers), login=login, password=password
        )
        with console.status("Connecting to the endpoint…"):
            connection = check_connection(probed)
        console.print(connection_line(probed, connection))
        source = _live(probed) if choose_live(ask.text) else _copy(url, headers, probed)
    except (KeyboardInterrupt, EOFError):
        return
    except EndpointError as exc:
        _app.err.print(f"[red]{exc}{_LIT_RED_CLOSE}")
        return
    except typer.Exit:
        return
    show(source, "en", plain=False, handles=False, concept=None)


def _live(probed: EndpointSource) -> EndpointSource:
    """*probed* set to stay live: the default graph only, nothing sized or counted."""
    return _changed(probed, live=True)


def _copy(url: str, headers: list[str] | None, probed: EndpointSource) -> EndpointSource:
    """The source to load a copy of: size the endpoint, then ask what to read and how much of it."""
    with console.status("Asking the endpoint about its size…"):
        info = probe(probed)
    for line in summary(probed, info):
        console.print(line)
    source, scope = _what_to_read(url, headers, probed, info)
    return _opened_as(source, scope)


def _opened_as(source: EndpointSource, scope: EndpointInfo) -> EndpointSource:
    """*source* set to load a copy of the size the reader picks, from the saved one when they prefer it."""
    if source.limited:
        limit = choose_limit(scope, available_memory(), ask.text, saved_limit())
        source = _changed(source, limit=limit)
        save_limit(limit)
    return _with_saved_copy(source, scope)


def _with_saved_copy(source: EndpointSource, scope: EndpointInfo) -> EndpointSource:
    """*source* set to read its saved copy when there is one and the reader prefers it to a fresh fetch."""
    copy = saved_copy(source)
    if copy is not None and choose_saved(copy, expected_triples(source, scope), ask.text):
        return _changed(source, saved=copy)
    return source


def _what_to_read(
    url: str, headers: list[str] | None, probed: EndpointSource, info: EndpointInfo
) -> tuple[EndpointSource, EndpointInfo]:
    """The source to read (default graph, a named one, or the reader's own query) and what is known of its size."""
    what = ask.text(
        "Read the [bold]default[/bold] graph, a named [bold]graph[/bold], or your own "
        "[bold]query[/bold]?",
        choices=list(_SOURCES),
        default="default",
    )
    if what == "graph":
        graph = ask.text(
            "Named graph IRI", **({"default": info.graphs[0][0]} if info.graphs else {})
        ).strip()
        narrowed, scope = graph_scope(probed, info, graph)
        return _signed_in(build_source(url, graph, None, narrowed.limit, headers), probed), scope
    if what == "query":
        query = ask.text("CONSTRUCT query (or a .rq file path)").strip()
        return _signed_in(build_source(url, None, query, saved_limit(), headers), probed), info
    return probed, info


def inspect_endpoint(source: EndpointSource) -> None:  # noqa: V103  # reached as _endpoint.inspect_endpoint
    """``ster inspect URL``: say what the endpoint holds and what reading it costs, read nothing."""
    try:
        inspect(source)
    except EndpointError as exc:
        _app.err.print(f"[red]{exc}{_LIT_RED_CLOSE}")
        raise typer.Exit(
            ExitCode.INVALID_RDF if isinstance(exc, NotRdfError) else ExitCode.FILE
        ) from None
