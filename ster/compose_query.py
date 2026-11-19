"""The composition root of ``ster-query``: an MCP server and an API over one SPARQL endpoint, and nothing else.

``ster`` is a terminal editor that can also serve; ``ster-query`` is for a machine that only answers questions. Its
whole data source is an endpoint address and the credentials to ask it, there is no terminal interface, no file and
no state in the home folder, and it is configured by flags or by the environment (a container has no flags to type).
This root imports neither the TUI, the ``typer`` command line nor the plugins, so that the install that runs it can
leave them out (see ``docs/architecture/ster-query-plan.md``).

Every setting has a flag and a variable; a flag wins. The endpoint password is read only from the environment,
never from a flag, which would leave it in the process list. A token that is not given is generated, printed once and
kept nowhere.
"""

from __future__ import annotations

import argparse
import os
import secrets
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TextIO

from .sparql_endpoint import DEFAULT_TIMEOUT, EndpointError, EndpointSource

PROGRAM = "ster-query"
DEFAULT_HOST = "127.0.0.1"  # NOSONAR - loopback by default; a container binds 0.0.0.0 on purpose, by flag or STER_HOST
DEFAULT_PORT = 8765
USAGE_ERROR = 2
_TOKEN_BYTES = 32


@dataclass(frozen=True)
class EndpointSettings:
    """The endpoint to query and what it takes to ask it."""

    url: str
    headers: tuple[tuple[str, str], ...]
    login: str | None
    password: str
    timeout: float


@dataclass(frozen=True)
class Token:
    """The bearer token clients must send, and whether it was made here (then it is shown once)."""

    value: str
    generated: bool


@dataclass(frozen=True)
class QueryConfig:
    """What ``ster-query`` was asked to do."""

    endpoint: EndpointSettings
    token: Token
    host: str
    port: int


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROGRAM,
        description="Serve an MCP server and an API over a SPARQL endpoint, read-only and live.",
        epilog=(
            "Every option has a variable: STER_ENDPOINT, STER_ENDPOINT_HEADERS (one 'Name: value' per line), "
            "STER_ENDPOINT_USER, STER_ENDPOINT_PASSWORD (only the environment), STER_TOKEN, STER_HOST, "
            "STER_PORT, STER_TIMEOUT. A flag wins over its variable."
        ),
    )
    parser.add_argument("--endpoint", help="the SPARQL endpoint URL to query (or STER_ENDPOINT)")
    parser.add_argument(
        "--header",
        action="append",
        default=[],
        metavar="'Name: value'",
        help="a header to send to the endpoint, e.g. an Authorization header; repeatable",
    )
    parser.add_argument(
        "--user", help="login for the endpoint (its password is STER_ENDPOINT_PASSWORD)"
    )
    parser.add_argument("--token", help="the bearer token clients must send; generated when absent")
    parser.add_argument("--host", help=f"address to bind (default {DEFAULT_HOST})")
    parser.add_argument("--port", type=int, help=f"port to bind (default {DEFAULT_PORT})")
    parser.add_argument(
        "--timeout",
        type=float,
        help=f"seconds to wait for the endpoint (default {DEFAULT_TIMEOUT:g})",
    )
    return parser


def _header(line: str) -> tuple[str, str]:
    name, separator, value = line.partition(":")
    if not separator or not name.strip():
        raise ValueError(f"A header is written 'Name: value', not {line!r}.")
    return name.strip(), value.strip()


def _headers(flags: Sequence[str], env: Mapping[str, str]) -> tuple[tuple[str, str], ...]:
    lines = [*env.get("STER_ENDPOINT_HEADERS", "").splitlines(), *flags]
    return tuple(_header(line) for line in lines if line.strip())


def parse(argv: Sequence[str], env: Mapping[str, str]) -> QueryConfig:
    """The configuration from *argv* and *env*; a usage error exits with the message argparse gives."""
    parser = _parser()
    args = parser.parse_args(list(argv))
    endpoint = args.endpoint or env.get("STER_ENDPOINT", "")
    if not endpoint:
        parser.error("an endpoint is required: --endpoint URL or STER_ENDPOINT")
    try:
        headers = _headers(args.header, env)
        port = args.port if args.port is not None else int(env.get("STER_PORT", DEFAULT_PORT))
        timeout = (
            args.timeout
            if args.timeout is not None
            else float(env.get("STER_TIMEOUT", DEFAULT_TIMEOUT))
        )
    except ValueError as exc:
        parser.error(str(exc))
    given = args.token or env.get("STER_TOKEN", "")
    return QueryConfig(
        endpoint=EndpointSettings(
            url=endpoint,
            headers=headers,
            login=args.user or env.get("STER_ENDPOINT_USER") or None,
            password=env.get("STER_ENDPOINT_PASSWORD", ""),
            timeout=timeout,
        ),
        token=Token(given or secrets.token_urlsafe(_TOKEN_BYTES), generated=not given),
        host=args.host or env.get("STER_HOST", DEFAULT_HOST),
        port=port,
    )


def source_of(config: QueryConfig) -> EndpointSource:
    """The endpoint, kept live: nothing is copied and nothing is written."""
    endpoint = config.endpoint
    return EndpointSource(
        endpoint.url,
        headers=endpoint.headers,
        login=endpoint.login,
        password=endpoint.password,
        timeout=endpoint.timeout,
        live=True,
    )


def _load_server_app():  # type: ignore[no-untyped-def]
    from .api import SSEBroadcaster, create_app  # noqa: PLC0415
    from .server_app import ServerApp  # noqa: PLC0415

    return ServerApp(create_app, SSEBroadcaster)


def main(
    argv: Sequence[str] | None = None,
    env: Mapping[str, str] | None = None,
    out: TextIO | None = None,
) -> int:
    """Run ``ster-query``: wire the web app, check the settings, serve until stopped."""
    from . import server_app  # noqa: PLC0415
    from .api_server import serve_target  # noqa: PLC0415
    from .serve_target import EndpointTarget  # noqa: PLC0415

    stream = out if out is not None else sys.stdout
    config = parse(sys.argv[1:] if argv is None else argv, os.environ if env is None else env)
    try:
        source = source_of(config)
    except EndpointError as exc:
        print(f"{PROGRAM}: {exc}", file=sys.stderr)
        return USAGE_ERROR
    server_app.install(_load_server_app)
    print(f"{PROGRAM}: serving {source.shown} (live, read-only)", file=stream)
    print(
        f"  MCP : http://{config.host}:{config.port}/mcp", file=stream
    )  # NOSONAR - the bind address
    if config.token.generated:
        print(f"  Token (generated, shown once, kept nowhere): {config.token.value}", file=stream)
    stream.flush()
    try:
        serve_target(EndpointTarget(source), config.host, config.port, token=config.token.value)
    except EndpointError as exc:
        print(f"{PROGRAM}: {exc}", file=sys.stderr)
        return 1
    return 0
