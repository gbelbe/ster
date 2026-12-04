"""Reading an ontology from a SPARQL endpoint (GraphDB, Fuseki, …), read-only.

The one place that speaks HTTP to an endpoint, so the rest of ster sees only a
:class:`Snapshot`. A snapshot is a copy: one CONSTRUCT is sent, its triples come
back as Turtle and become an ordinary in-memory taxonomy with no file behind it,
so every view works and editing is refused for want of somewhere to save.

Three sources are supported — the default graph, one named graph, or the
reader's own CONSTRUCT query. The row limit exists because an endpoint can hold
millions of triples and the model lives in memory; it is applied to the two
generated queries and reported when it is reached. A query written by the reader
is sent as written, since rewriting someone's SPARQL to add a limit would mean
parsing it.
"""

from __future__ import annotations

import http.client
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Final, cast

from . import endpoint_advice, endpoint_cache, graph_origin, paths
from . import endpoint_credentials as _credentials
from . import endpoint_history as _history_rules
from ._version import __version__
from .core.ports import Progress, SourceLoader
from .dependencies import Dependency
from .model import Taxonomy
from .query_fault import ENDPOINT_OVERLOADED, TIMEOUT

if TYPE_CHECKING:
    from . import live_schema

DEFAULT_LIMIT: Final = 100_000
_ACCEPT: Final = "text/turtle"
_ENCODING: Final = "utf-8"
DEFAULT_TIMEOUT: Final = 600.0
_CHUNK_BYTES: Final = 64 * 1024
_MAX_ANSWER_MB: Final = 512
_MAX_ANSWER_BYTES: Final = _MAX_ANSWER_MB * 1024 * 1024
_SELECT_ANSWER_BYTES: Final = 1024 * 1024  # a count and a list of graphs: far less than this
_QUERY_ANSWER_BYTES: Final = (
    16 * 1024 * 1024
)  # a page of rows (a thousand at most) with long URIs: far less
_ERROR_BODY_BYTES: Final = 400
_ERROR_BODY_CHARS: Final = 200
_REDIRECT_CODES: Final = range(300, 400)
_AUTH_CODES: Final = (401, 403)
_TOO_MANY_REQUESTS: Final = 429
_MS_PER_S: Final = 1000
_SERVER_ERROR_CODES: Final = range(500, 600)
_FIRST_PRINTABLE = 32  # below it: ASCII control characters
_DELETE = 127
_HEADER_NAME = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")
_CONFIG_FILE = paths.config_dir() / "endpoint.json"

# A prologue declaration the query form may follow (comments are skipped line by line,
# since a "#" inside an IRI such as <https://e#> is not a comment).
_DECLARATION = re.compile(r"(?:PREFIX\s+[^\s:]*:\s*<[^>]*>|BASE\s+<[^>]*>)", re.I)
_CONSTRUCT_FORM = re.compile(r"(?:CONSTRUCT|DESCRIBE)\b", re.I)


class EndpointError(Exception):
    """The endpoint could not give us a graph; the message says why, in plain words.

    *code* is the failure code a kind of error stands for (see :mod:`ster.query_fault`); None leaves the name to the
    asker, who knows what it was asking.
    """

    code: str | None = None


class EndpointTimeout(EndpointError):
    """The endpoint did not answer in time: slow or busy, which is not the same as unreachable."""

    code = TIMEOUT


class EndpointServerError(EndpointError):
    """The endpoint's own engine answered with a server error (HTTP 5xx); *status* says which."""

    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.status = status


class EndpointUnreachable(EndpointError):
    """No connection could be made to the endpoint (unknown host, refused, no route, or no answer to the connect).

    Not :class:`EndpointTimeout`: a slow endpoint is there and answers late, while here nothing answers at all, so
    waiting longer or trying a smaller question will not help; the network, the VPN or the address is what to check.
    """


class EndpointRateLimited(EndpointError):
    """The endpoint answered 429: it is limiting this client. *retry_after_s* is what it asked us to wait, if it said."""

    code = ENDPOINT_OVERLOADED

    def __init__(self, message: str, retry_after_s: float | None = None) -> None:
        super().__init__(message)
        self.retry_after_s = retry_after_s


class EndpointAuthError(EndpointError):
    """The endpoint refused the credentials (or the lack of them): nothing else it says can be relied on."""


class NotRdfError(EndpointError):
    """The endpoint answered, but not with RDF ster can read (a login page, an empty reply)."""


def parse_headers(raw: list[str] | None) -> tuple[tuple[str, str], ...]:
    """``["Name: value", …]`` as header pairs; a malformed one is an :class:`EndpointError`."""
    pairs = []
    for item in raw or []:
        name, sep, value = item.partition(":")
        if not sep or not name.strip():
            raise EndpointError(f"A header must look like 'Name: value', not {item!r}.")
        pairs.append((name.strip(), value.strip()))
    return tuple(pairs)


def display_url(url: str) -> str:
    """*url* without credentials, query string or fragment: safe to print or log.

    A token in the query string or a user:password@ prefix must not end up in an
    error message, a status line or a CI log.
    """
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return "<invalid URL>"
    if not parts.netloc:
        return url.partition("?")[0].partition("#")[0].rpartition("@")[2]
    return f"{parts.scheme}://{parts.netloc.rpartition('@')[2]}{parts.path}"


def _check_url(url: str) -> None:
    """Refuse a URL no HTTP client could send, before any request is made."""
    try:
        parts = urllib.parse.urlsplit(url)
        parts.port  # noqa: B018 — raises ValueError for a port that is not a number
    except ValueError:
        raise EndpointError("The endpoint URL is not valid (check the host and port).") from None
    shown = display_url(url)
    if parts.scheme not in ("http", "https"):
        raise EndpointError(f"{shown!r} is not an http(s) SPARQL endpoint URL.")
    if not parts.hostname:
        raise EndpointError(f"{shown!r} has no host name.")
    if parts.username is not None or parts.password is not None:
        raise EndpointError(
            "The URL must not carry a user name or password; "
            "send credentials with --header 'Authorization: …'."
        )
    if not url.isascii() or any(
        c.isspace() or ord(c) < _FIRST_PRINTABLE or ord(c) == _DELETE for c in url
    ):
        raise EndpointError(
            f"{shown!r} must not contain spaces, control or non-ASCII characters "
            "(percent-encode them)."
        )


def _check_header(name: str, value: str) -> None:
    """Refuse a header that would break the request (or smuggle another one in)."""
    if not _HEADER_NAME.fullmatch(name):
        raise EndpointError(f"{name!r} is not a valid HTTP header name.")
    try:
        value.encode("latin-1")
    except UnicodeEncodeError:
        raise EndpointError(f"The value of header {name!r} must be Latin-1 text.") from None
    if any(c in value for c in "\r\n\0"):
        raise EndpointError(f"The value of header {name!r} must not contain line breaks.")


@dataclass(frozen=True)
class EndpointTarget:
    """What is asked of an endpoint: its address, the graph or the query, and how many rows at most."""

    url: str
    graph: str | None = None
    query: str | None = None
    limit: int = DEFAULT_LIMIT


@dataclass(frozen=True)
class EndpointSource(EndpointTarget):
    """Where to read from and what to ask for: the target, and how to reach it.

    *headers* (e.g. an Authorization header) are sent as given and never stored,
    logged or repeated in an error message.
    """

    headers: tuple[tuple[str, str], ...] = field(default=(), repr=False)
    timeout: float = DEFAULT_TIMEOUT
    login: str | None = None
    password: str = field(default="", repr=False)
    saved: endpoint_cache.SavedCopy | None = None  # read this copy instead of asking the endpoint
    live: bool = (
        False  # read the schema only; the queries stay at the endpoint (see ster.live_source)
    )

    def __post_init__(self) -> None:
        _check_url(self.url)
        for name, value in self.request_headers():
            _check_header(name, value)
        if self.login and ":" in self.login:
            raise EndpointError("The login must not contain ':'.")
        if self.timeout <= 0:
            raise EndpointError("The timeout must be more than 0 seconds.")
        if self.graph and self.query:
            raise EndpointError("Give either a named graph or a query, not both.")
        if self.live and (self.graph or self.query):
            raise EndpointError("A live session reads the default graph only.")
        if self.limit < 1:
            raise EndpointError("The row limit must be at least 1.")
        if self.query is not None and not _is_construct(self.query):
            raise EndpointError(
                "The query must be a CONSTRUCT (or DESCRIBE): ster builds its model from triples."
            )

    def request_headers(self) -> tuple[tuple[str, str], ...]:
        """The headers to send: the given ones, plus Basic authentication for a login.

        An ``Authorization`` header given explicitly wins over the login.
        """
        if not self.login or any(name.lower() == "authorization" for name, _ in self.headers):
            return self.headers
        value = _credentials.basic_value(self.login, self.password)
        return (*self.headers, ("Authorization", value))

    @property
    def shown(self) -> str:
        """The URL as safe to print: no credentials, no query string."""
        return display_url(self.url)

    @property
    def limited(self) -> bool:
        """True when the row limit is part of the query sent (not for a custom query)."""
        return self.query is None


@dataclass(frozen=True)
class Snapshot:
    """What an endpoint answered: the taxonomy, how many triples, and whether the limit cut it."""

    taxonomy: Taxonomy
    triples: int
    truncated: bool
    fetched_at: datetime | None = (
        None  # when the endpoint answered; a saved copy keeps its own time
    )
    from_saved: bool = False
    note: str | None = (
        None  # something the reader should know about how this was read (a live schema that failed)
    )

    @property
    def empty(self) -> bool:
        """True when the endpoint answered with no triples at all."""
        return self.triples == 0


def _is_construct(query: str) -> bool:
    """True when *query*, past its comments and PREFIX/BASE declarations, is a CONSTRUCT or DESCRIBE."""
    rest = query
    while True:
        rest = rest.lstrip()
        if rest.startswith("#"):
            rest = rest.partition("\n")[2]
            continue
        declaration = _DECLARATION.match(rest)
        if declaration is None:
            break
        rest = rest[declaration.end() :]
    return _CONSTRUCT_FORM.match(rest) is not None


def build_query(source: EndpointSource) -> str:
    """The query to send: the reader's own, else the default or named graph, limited."""
    if source.query is not None:
        return source.query
    pattern = "?s ?p ?o"
    if source.graph:
        pattern = f"GRAPH <{source.graph}> {{ {pattern} }}"
    return f"CONSTRUCT {{ ?s ?p ?o }} WHERE {{ {pattern} }} LIMIT {source.limit}"


# Who is asking. urllib's own "Python-urllib/3.x" is refused by endpoints that apply the Wikimedia robot policy
# (Wikidata answers 403), so ster names itself and says where to reach the project; the reader's own User-Agent,
# given as a header, replaces it.
USER_AGENT: Final = f"ster/{__version__} (+https://github.com/RDFLib/ster)"


def _add_headers(request: urllib.request.Request, source: EndpointSource) -> None:
    """Name ster to the endpoint, then add the reader's own headers, which win (a login's Authorization too)."""
    request.add_header("User-Agent", USER_AGENT)
    for name, value in source.request_headers():
        request.add_header(name, value)


def server_limit_field(wait_s: float) -> dict[str, str]:
    """The form field that asks the store itself to stop a query after *wait_s*, or nothing when none is configured.

    The SPARQL protocol has no such parameter and stores differ (Fuseki and Stardog ``timeout``, Blazegraph
    ``maxQueryTimeMillis``, GraphDB only a repository setting), so it is off until ``endpoint.json`` names the
    store's own: ``server_timeout_param`` and, when it counts milliseconds, ``server_timeout_unit``.
    """
    name = saved_setting("server_timeout_param")
    if not isinstance(name, str) or not name.strip():
        return {}
    scale = _MS_PER_S if saved_setting("server_timeout_unit") == "milliseconds" else 1
    return {name.strip(): str(max(1, round(wait_s * scale)))}


def _request(source: EndpointSource, query: str | None = None) -> urllib.request.Request:
    text = build_query(source) if query is None else query
    form = {"query": text, **server_limit_field(source.timeout)}
    body = urllib.parse.urlencode(form).encode(_ENCODING)
    request = urllib.request.Request(  # noqa: S310 — scheme checked in EndpointSource
        source.url,
        data=body,
        headers={"Accept": _ACCEPT, "Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    _add_headers(request, source)
    return request


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect: it would turn the POST into a bodiless GET and send
    the caller's headers (an Authorization token) on to whichever host it names."""

    def redirect_request(self, *_args, **_kwargs):  # noqa: V105
        return None


# what the HTTPS client needs to trust the certificates of this computer rather than Python's own list
_TRUSTSTORE = Dependency("truststore", "truststore>=0.9")


def _ssl_context() -> ssl.SSLContext:
    """Certificates checked against the operating system's store, so an endpoint behind a company's own authority
    (a proxy that re-signs traffic, a private CA) is trusted as it is by the browser and curl. Python's own list
    does not know those authorities. Falls back to Python's list when ``truststore`` is not installed."""
    if not _TRUSTSTORE.is_installed():
        return ssl.create_default_context()
    import truststore  # noqa: PLC0415

    return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


def _certificate_advice() -> str:
    """What to do about a certificate that cannot be verified."""
    if not _TRUSTSTORE.is_installed():
        return _TRUSTSTORE.missing_message("Trusting this computer's certificates")
    return (
        "ster trusts the certificates of this computer; if your company's authority is missing "
        "there, point SSL_CERT_FILE at a bundle that holds it."
    )


_OPENER = urllib.request.build_opener(
    _NoRedirect, urllib.request.HTTPSHandler(context=_ssl_context())
)


def fetch(
    source: EndpointSource, progress: Progress | None = None, *, query: str | None = None
) -> bytes:
    """The endpoint's Turtle answer to *query* (else :func:`build_query`), or an :class:`EndpointError`.

    ``source.timeout`` bounds the wait for each reply *and* the whole transfer, so a
    server that trickles bytes cannot hold the caller for longer than it.
    """
    _say(progress, 5, "Contacting the endpoint")
    deadline = time.monotonic() + source.timeout
    try:
        with _OPENER.open(_request(source, query), timeout=source.timeout) as response:
            _say(progress, 30, "Receiving triples")
            return _read_answer(response, source, deadline)
    except (http.client.HTTPException, OSError) as exc:  # an HTTPError is an OSError
        raise _endpoint_error(source, exc) from None


def _endpoint_error(
    source: EndpointSource, exc: http.client.HTTPException | OSError, timeout: float | None = None
) -> EndpointError:
    """What went wrong talking to *source*, in plain words (an HTTP error, a cut connection, a timeout, no route).

    *timeout* is the wait that was applied when it is not the source's own."""
    if isinstance(exc, urllib.error.HTTPError):
        message = _http_message(source, exc)
        if exc.code in _AUTH_CODES:
            return EndpointAuthError(message)
        if exc.code in _SERVER_ERROR_CODES:
            return EndpointServerError(message, exc.code)
        if exc.code == _TOO_MANY_REQUESTS:
            return EndpointRateLimited(message, _retry_after(exc))
        return EndpointError(message)
    if isinstance(exc, http.client.HTTPException):
        return EndpointError(
            f"{source.shown} closed the connection before the answer was complete "
            f"({type(exc).__name__}). {endpoint_advice.dropped()}"
        )
    reason = getattr(exc, "reason", exc)  # URLError is an OSError
    if isinstance(reason, ssl.SSLCertVerificationError):
        return EndpointError(_could_not_reach(source, f"{reason}. {_certificate_advice()}"))
    waited = source.timeout if timeout is None else timeout
    if isinstance(exc, urllib.error.URLError):  # urllib wraps what went wrong while connecting
        return _unreachable(source, reason, waited)
    if isinstance(reason, TimeoutError):
        return EndpointTimeout(
            f"{source.shown} did not answer within {waited:g} s. {endpoint_advice.slow()}"
        )
    return EndpointError(_could_not_reach(source, reason))


def _unreachable(source: EndpointSource, reason: object, waited: float) -> EndpointUnreachable:
    """No connection was made to *source*: what happened, and what to check."""
    return EndpointUnreachable(
        _could_not_reach(source, endpoint_advice.unreachable(reason, waited))
    )


def _could_not_reach(source: EndpointSource, why: object) -> str:
    return f"Could not reach {source.shown}: {why}"


def _not_results(source: EndpointSource) -> NotRdfError:
    return NotRdfError(f"{source.shown} did not answer a SPARQL query with results.")


def _post_query(source: EndpointSource, query: str, timeout: float, limit: int) -> dict:
    """*query* sent to *source* and its ``application/sparql-results+json`` answer, decoded.

    *timeout* bounds the whole request and is the caller's; at most *limit* bytes of the answer are read.
    """
    request = urllib.request.Request(  # noqa: S310 — scheme checked in EndpointSource
        source.url,
        data=urllib.parse.urlencode({"query": query, **server_limit_field(timeout)}).encode(
            _ENCODING
        ),
        headers={
            "Accept": "application/sparql-results+json",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    _add_headers(request, source)
    try:
        with _OPENER.open(request, timeout=timeout) as response:
            body = response.read(limit)
    except (http.client.HTTPException, OSError) as exc:  # an HTTPError is an OSError
        raise _endpoint_error(source, exc, timeout) from None
    try:
        answer = json.loads(body.decode(_ENCODING))
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        raise _not_results(source)
    return answer


NAMESPACES_TIMEOUT_S: Final = 5.0  # the prefixes are a courtesy: never waited for as a query is


def namespaces(source: EndpointSource) -> dict[str, str]:
    """The prefixes *source* keeps, from its ``namespaces`` resource (the RDF4J protocol, which GraphDB also speaks).

    Best effort, and silent: a store without the resource, one that keeps none, one that is slow or whose answer
    is not what was asked for has no namespaces to give, which is an answer and not a fault.
    """
    request = urllib.request.Request(  # noqa: S310  # scheme checked in EndpointSource
        f"{source.url.rstrip('/')}/namespaces",
        headers={"Accept": "application/sparql-results+json"},
        method="GET",
    )
    _add_headers(request, source)
    try:
        with _OPENER.open(request, timeout=NAMESPACES_TIMEOUT_S) as response:
            answer = json.loads(response.read(_SELECT_ANSWER_BYTES).decode(_ENCODING))
        return {
            row["prefix"]["value"]: row["namespace"]["value"]
            for row in answer["results"]["bindings"]
        }
    except (http.client.HTTPException, OSError, ValueError, KeyError, TypeError):
        return {}


def select(source: EndpointSource, query: str, timeout: float) -> list[dict[str, str]]:
    """The rows of a SPARQL ``SELECT`` against *source*, each as ``{variable: value}``.

    For asking an endpoint about itself (how many triples, which graphs) before reading it. *timeout* bounds the
    whole request, and it is the caller's: a probe must fail fast where a load may wait minutes.
    """
    answer = _post_query(source, query, timeout, _SELECT_ANSWER_BYTES)
    try:
        return [
            {var: cell["value"] for var, cell in row.items()}
            for row in answer["results"]["bindings"]
        ]
    except (KeyError, TypeError, AttributeError):
        raise _not_results(source) from None


@dataclass(frozen=True)
class RemoteAnswer:
    """What an endpoint answered to a ``SELECT`` (*columns* and *rows*, as text) or an ``ASK`` (*boolean*)."""

    columns: list[str]
    rows: list[list[str]]
    boolean: bool | None = None


def query(source: EndpointSource, text: str, timeout: float) -> RemoteAnswer:
    """*text*, a SPARQL ``SELECT`` or ``ASK``, run on *source*: columns in the order the endpoint names them.

    A variable a row leaves unbound is an empty cell. *timeout* bounds the whole request. Raises
    :class:`EndpointError` (a timeout is :class:`EndpointTimeout`) and :class:`NotRdfError` when the answer is
    not SPARQL results.
    """
    answer = _post_query(source, text, timeout, _QUERY_ANSWER_BYTES)
    try:
        if "boolean" in answer:
            return RemoteAnswer([], [], bool(answer["boolean"]))
        columns = list(answer["head"]["vars"])
        rows = [
            [row.get(name, {}).get("value", "") for name in columns]
            for row in answer["results"]["bindings"]
        ]
    except (KeyError, TypeError, AttributeError):
        raise _not_results(source) from None
    return RemoteAnswer(columns, rows)


def _read_answer(response, source: EndpointSource, deadline: float) -> bytes:
    """The whole body, within the deadline and the size cap, and never silently cut short."""
    chunks: list[bytes] = []
    size = 0
    while chunk := response.read1(_CHUNK_BYTES):
        size += len(chunk)
        if size > _MAX_ANSWER_BYTES:
            raise EndpointError(
                f"The answer from {source.shown} is over {_MAX_ANSWER_MB} MB; "
                "ask for less (a LIMIT in your query)."
            )
        if time.monotonic() > deadline:
            raise EndpointError(
                f"{source.shown} was still sending after {source.timeout:g} s; gave up."
            )
        chunks.append(chunk)
    if response.length:  # the server promised more bytes than it sent
        raise http.client.IncompleteRead(b"".join(chunks), response.length)
    return b"".join(chunks)


def _retry_after(exc: urllib.error.HTTPError) -> float | None:
    """The seconds a ``Retry-After`` header asks to wait; None when absent or given as a date."""
    try:
        return max(0.0, float(exc.headers.get("Retry-After", "")))
    except ValueError:
        return None


def _http_message(source: EndpointSource, exc: urllib.error.HTTPError) -> str:
    """Why the endpoint refused: its status, what it said, and what to try."""
    message = f"{source.shown} answered {exc.code} {exc.reason}"
    if exc.code in _REDIRECT_CODES:
        where = exc.headers.get("Location")
        if not where:
            return f"{message}."
        target = display_url(urllib.parse.urljoin(source.url, where))
        return f"{message}, redirecting to {target}. Use that URL (ster does not follow redirects)."
    detail = _error_detail(exc)
    message = f"{message}: {detail}" if detail else message
    if not message.endswith("."):
        message += "."
    advice = endpoint_advice.refused(exc.code)
    return f"{message} {advice}" if advice else message


def _error_detail(exc: urllib.error.HTTPError) -> str:
    """The first line of the error body (GraphDB puts its SPARQL parse error there)."""
    try:
        body = exc.read(_ERROR_BODY_BYTES).decode(_ENCODING, errors="replace")
    except (OSError, http.client.HTTPException):
        return ""
    lines = [line.strip() for line in body.splitlines() if line.strip()]
    if not lines or lines[0].startswith("<"):  # an HTML error page says nothing useful
        return ""
    return lines[0][:_ERROR_BODY_CHARS]


def _say(progress: Progress | None, percent: int, message: str) -> None:
    if progress is not None:
        progress(percent, message)


def _snapshot_of(source: EndpointSource, data: bytes, progress: Progress | None) -> Snapshot:
    """Build the read-only taxonomy and query store from the Turtle in *data*."""
    from . import store  # noqa: PLC0415

    _say(progress, 60, "Building the model")
    try:
        taxonomy = store.taxonomy_from_bytes(data)
    except Exception as exc:  # noqa: BLE001 — any parser's complaint means "not RDF"
        raise NotRdfError(f"{source.shown} did not return RDF ({_gist(exc)}).") from None
    if source.live:
        return _live_snapshot(source, taxonomy, data)
    _say(progress, 90, "Preparing the query engine")
    triples = store.attach_query_store(taxonomy, data) or 0
    truncated = source.limited and triples >= source.limit
    return Snapshot(taxonomy, triples, truncated)


def _live_snapshot(source: EndpointSource, taxonomy: Taxonomy, data: bytes) -> Snapshot:
    """The schema as the model, and the endpoint marked as where this session's queries go (no local store)."""
    from . import live_schema  # noqa: PLC0415
    from .graph_source import LIVE_ENDPOINT_ATTRIBUTE  # noqa: PLC0415
    from .store import count_triples  # noqa: PLC0415

    setattr(taxonomy, LIVE_ENDPOINT_ATTRIBUTE, source)
    triples = count_triples(data)
    return Snapshot(taxonomy, triples, triples >= live_schema.SCHEMA_TRIPLES_CAP)


def load(source: EndpointSource, progress: Progress | None = None) -> Snapshot:
    """Read *source* (its saved copy when it has one, else the endpoint) and build the read-only taxonomy.

    A fresh read that gave something to browse is remembered: the endpoint goes into the history and the answer
    is saved, so the next time can start from it.
    """
    if source.saved is not None:
        snapshot = _snapshot_of(source, endpoint_cache.read(source.saved), progress)
        return cast(
            Snapshot, replace(snapshot, fetched_at=source.saved.fetched_at, from_saved=True)
        )
    data, note, _status = _read(source, progress)
    snapshot = cast(
        Snapshot,
        replace(_snapshot_of(source, data, progress), fetched_at=datetime.now(UTC), note=note),
    )
    # an endpoint that gave nothing to browse is not one worth coming back to; a live one still answers queries
    if not snapshot.empty or source.live:
        _remember(source, data, snapshot)
    return snapshot


def _read(
    source: EndpointSource, progress: Progress | None
) -> tuple[bytes, str | None, live_schema.SchemaStatus | None]:
    """What *source* gave: its Turtle, and for a live session which parts of the schema could not be read.

    Reading the schema is a convenience (the tree); the queries are the point. A store that cannot answer a part of
    the schema question in time, or at all, still answers queries, so the session opens with what was read and says
    what was not. A refusal of the credentials is not forgiven: no query would be answered either.
    """
    if not source.live:
        return fetch(source, progress), None, None
    from . import live_schema  # noqa: PLC0415  # live_schema imports this module

    read = live_schema.read_schema(source, progress)
    return read.data, read.status.note(), read.status


def _confirm_reachable(source: EndpointSource, progress: Progress | None) -> None:
    """Fail within seconds, naming the cause, when *source* cannot be reached or refuses the login.

    Without it a host that never answers holds the load at its first step for the whole timeout. A slow endpoint
    is not refused here: only unreachable, refused or erroring ones raise, like a read would.
    """
    from .endpoint_probe import PROBE_TIMEOUT_S, ping  # noqa: PLC0415  # it imports this module

    _say(progress, 2, f"Checking that the endpoint answers (up to {PROBE_TIMEOUT_S:g} s)")
    ping(source)


def _remember(source: EndpointSource, data: bytes, snapshot: Snapshot) -> None:
    """Keep what an endpoint gave: its address for the menu, its answer for next time."""
    remember_endpoint(source.url)
    if source.login:
        _credentials.remember(source.shown, source.login, source.password)
    if source.live:
        return  # a schema is not the endpoint's content: a saved copy of it would stand in for a real one
    fetched = endpoint_cache.Fetched(
        source.url,
        source.graph,
        source.query,
        snapshot.triples,
        snapshot.truncated,
        source.limit if source.limited else None,
        snapshot.fetched_at or datetime.now(UTC),
    )
    endpoint_cache.store(fetched, data)


def saved_copy(source: EndpointSource) -> endpoint_cache.SavedCopy | None:
    """The saved copy that can stand in for reading *source*, if there is one."""
    copy = endpoint_cache.lookup(source.url, source.graph, source.query)
    limit = source.limit if source.limited else None
    return copy if copy is not None and endpoint_cache.usable(copy, limit) else None


def _origin_of(source: EndpointSource, snapshot: Snapshot) -> graph_origin.GraphOrigin:
    """What the session records about the graph it just loaded."""
    now = datetime.now(UTC)
    scope = graph_origin.EndpointScope(
        source.shown,
        source.graph,
        source.query is not None,
        endpoint_cache.key_for(source.url, source.graph, source.query),
    )
    return graph_origin.GraphOrigin(
        scope=scope,
        fetched_at=snapshot.fetched_at or now,
        loaded_at=now,
        triples=snapshot.triples,
        truncated=snapshot.truncated,
        limit=source.limit if source.limited else None,
        loaded_from=_loaded_from(source, snapshot),
    )


def _loaded_from(source: EndpointSource, snapshot: Snapshot) -> str:
    if source.live:
        return "endpoint (live)"
    return "saved copy" if snapshot.from_saved else "endpoint"


_LIVE_NOTICE = "Live: your queries go to the endpoint, and nothing of its data is copied here. "


def _live_notice(snapshot: Snapshot) -> str:
    if snapshot.note and snapshot.empty:
        return f"{_LIVE_NOTICE}The schema could not be read, so the tree is empty: {snapshot.note}"
    if snapshot.note:
        return f"{_LIVE_NOTICE}Part of the schema could not be read, so the tree is incomplete: {snapshot.note}"
    notice = (
        f"{_LIVE_NOTICE}The tree shows the schema only (classes and properties, no individuals)."
    )
    if snapshot.truncated:
        notice += f" The schema itself was cut at {snapshot.triples:,} triples."
    return notice


def _notice_for(snapshot: Snapshot, source: EndpointSource) -> str | None:
    if source.live:
        return _live_notice(snapshot)
    if source.saved is not None:
        age = endpoint_cache.age_text(source.saved.fetched_at, datetime.now(UTC))
        return f"Loaded the saved copy from {age} ago. Press R to fetch it again."
    if snapshot.empty:
        return "The endpoint answered, but with no triples."
    if snapshot.truncated:
        return (
            f"Showing the first {snapshot.triples:,} triples: the row limit "
            f"({source.limit:,}) was reached. Raise it with --limit and press R to re-fetch."
        )
    return None


def loader_for(source: EndpointSource) -> SourceLoader:
    """The TUI's loader for *source*: the model, plus a notice (saved copy, empty, or cut short by the limit).

    A saved copy is read once, at start; ``R`` then asks the endpoint.
    """
    current = [source]

    def _load(progress: Progress | None) -> tuple[Taxonomy, str | None]:
        used = current[0]
        current[0] = replace(source, saved=None)
        if used.saved is None:  # a saved copy is read from disk: no endpoint to wait for
            _confirm_reachable(used, progress)
        snapshot = load(used, progress)
        graph_origin.set_origin(_origin_of(used, snapshot))
        return snapshot.taxonomy, _notice_for(snapshot, used)

    return _load


def _gist(exc: Exception) -> str:
    return str(exc).strip().splitlines()[0][:120] if str(exc).strip() else type(exc).__name__


# ── what is remembered between runs: the row limit and the endpoints that worked ──


def _read_config() -> dict:
    """The stored preferences; empty when the file is missing, unreadable or not an object."""
    try:
        data = json.loads(_CONFIG_FILE.read_text(encoding=_ENCODING))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _update_config(**changes: object) -> None:
    """Merge *changes* into the stored preferences, keeping the rest. Best-effort."""
    try:
        _CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        _CONFIG_FILE.write_text(json.dumps({**_read_config(), **changes}), encoding=_ENCODING)
    except OSError:
        pass


def saved_setting(name: str) -> object:
    """What the preferences hold under *name*, unchecked; None when nothing is stored."""
    return _read_config().get(name)


def saved_limit() -> int:
    """The row limit last chosen in the menu, else :data:`DEFAULT_LIMIT`."""
    value = _read_config().get("limit")
    return value if isinstance(value, int) and value >= 1 else DEFAULT_LIMIT


def save_limit(limit: int) -> None:
    """Remember *limit* as the default for the next endpoint. Best-effort."""
    _update_config(limit=limit)


def endpoint_history() -> list[str]:
    """The endpoints that loaded properly, most recent first (at most ten)."""
    return _history_rules.entries(_read_config().get("history"))


def remember_endpoint(url: str) -> None:
    """Put *url* at the top of the history, without credentials or query string. Best-effort."""
    _update_config(history=_history_rules.bumped(endpoint_history(), display_url(url)))
