"""Server lifecycle for the ster ontology API.

Handles:
- Bearer-token creation / persistence
- File watching via watchfiles (reloads taxonomy + broadcasts SSE on change)
- Uvicorn startup
"""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import server_app, warmup
from .server_settings import (
    _load_or_create_token,
    configured_server,
    load_graph_viz_config,  # noqa: F401  # still imported from here by api.py, talk_to_graph, tui/app/_helpers
    load_token,  # noqa: F401
    token_file,
)
from .viz_discovery import build_registry

if TYPE_CHECKING:
    from .serve_target import ServeTarget

# A renderer for the server's HTML landing pages: (taxonomy, root_uri, token) -> html.
# Injected by the caller so this module stays free of any front-end feature
# (the VOWL graph passes ``render_vowl_html``; the MCP server passes nothing).
# (taxonomy, root_uri, token, full): the model's graph page; a query result is drawn by the graph tool.
HtmlRenderer = Callable[[Any, str | None, str, bool], str]

# The key the published model lives under in ``app.state._ster``; named once
# so the six places that read or republish it cannot drift apart.
_LIT_TAXONOMY = "taxonomy"
# The landing-page callable's key in the shared server state. Named for the
# same reason as _LIT_TAXONOMY: three places read or write it, and a typo in
# one of them is a 501 nobody can grep for.
_LIT_HTML_FN = "html_fn"


def load_server_config() -> tuple[str, int]:
    """The (url, port) this process's own server answers on.

    That is the configured port, unless another ster already holds it and this one took the next free port (see
    ``start_background``): every link, view and page opened from here must follow the port actually bound.
    """
    url, port = configured_server()
    return url, _bg.port or port


def bound_port() -> int | None:
    """The port this process's background server is listening on, None when it has none."""
    return _bg.port if _bg.app is not None else None


def _start_file_watcher(
    file_path: Path,
    app: Any,  # FastAPI app — typed as Any to avoid hard import
    loop: asyncio.AbstractEventLoop,
    context: list[Path] | None = None,
) -> None:
    """Reload taxonomy and broadcast SSE whenever the source file changes.

    The reload carries *context* too. Without it the first edit would drop every
    context entity from the live view — the file on disk is only the editable
    half, so re-reading it alone is not the same graph.
    """
    import watchfiles  # deferred — only available when ster[api] is installed

    from .store import load

    broadcaster = app.state._ster["broadcaster"]  # type: ignore[attr-defined]

    def _watch() -> None:
        for _ in watchfiles.watch(file_path):
            try:
                reloaded = load(file_path, context=context or [])
                app.state._ster[_LIT_TAXONOMY] = reloaded  # type: ignore[attr-defined]
                broadcaster.notify(loop)
            except Exception:  # noqa: BLE001
                pass  # don't kill the watcher on a parse error

    thread = threading.Thread(target=_watch, daemon=True, name="ster-file-watcher")
    thread.start()


# ── Background (non-blocking) server ──────────────────────────────────────────
#
# ``serve()`` below blocks, which suits ``ster serve``. Long-running front-ends
# (the TUI) instead need the server running *alongside* them, so they can keep
# rendering while the API answers requests. Everything here is feature-agnostic:
# the VOWL graph viewer and the MCP context server both start the same server
# and differ only in the HTML renderer they inject.


@dataclass
class _Background:
    """The one running background server, if any."""

    app: Any = None
    broadcaster: Any = None
    loop: Any = None
    running: bool = False
    port: int | None = (
        None  # where it actually listens, which is not the configured port when that was taken
    )

    def reset(self) -> None:
        self.app = self.broadcaster = self.loop = self.port = None
        self.running = False


_bg = _Background()


def is_running() -> bool:
    """True when a background API server is up (vs. no server / a static fallback)."""
    return _bg.app is not None


def is_serving() -> bool:
    """True once the background server is bound and answering on its port.

    ``is_running`` is true from the moment the app exists, which is before the bind: for a second ster that is
    several seconds in which the server may still fail, and anything opened then would follow the configured port,
    which belongs to the other ster.
    """
    return _bg.running


def current_app() -> Any | None:
    """The running background FastAPI app, or None."""
    return _bg.app


def push_taxonomy(taxonomy: Any, changed: Sequence[str] = ()) -> None:
    """Publish an updated *taxonomy* to the running server and wake SSE subscribers.

    *changed* names the files another program changed, for the notice the open pages show.
    """
    if _bg.app is None:
        return
    _bg.app.state._ster[_LIT_TAXONOMY] = taxonomy
    warmup.start(taxonomy)
    _bg.broadcaster.notify(_bg.loop, changed)


def _persist_to_working_file(state: dict[str, Any], tax: Any) -> None:
    """Save *tax* to whatever file the session currently treats as writable.

    Read from the live state on every save rather than closed over when the
    server started: the editor can change which file is writable underneath a
    running server (see :func:`publish_session`), and a captured path would
    keep writing every later edit into the file the server happened to open with.
    """
    target = state.get("file_path")
    if target is not None:
        from .store import save  # noqa: PLC0415

        save(tax, target)


def publish_session(taxonomy: Any, file_path: Path, context: list[Path]) -> None:
    """Republish the session after the editor changed which file is writable.

    ``push_taxonomy``'s sibling: the model alone is not enough, because "what
    may be edited" is answered from three places that each cache it.

    * ``taxonomy`` — its ``context_file_of`` is what ``_require_editable`` reads,
      so the 403s move with it.
    * ``file_path`` — the save target and the raw-ontology view. It is read from
      this state on every use rather than closed over, so that republishing here
      is enough to redirect writes.
    * ``_mutation_backend`` — a lazily built ``(service, workspace, path)``
      cached for the life of the app. Left alone, every later write would go
      through the *previous* file's workspace and land in the previous file, so
      it is dropped and rebuilt against the new state on the next mutation.

    A no-op when no server is running: the TUI starts one best-effort (a taken
    port means no MCP that session) and switching files must work regardless.
    """
    if _bg.app is None:
        return
    state = _bg.app.state._ster
    state[_LIT_TAXONOMY] = taxonomy
    warmup.start(taxonomy)
    state["file_path"] = file_path
    state["context"] = list(context)
    state.pop("_mutation_backend", None)
    _bg.broadcaster.notify(_bg.loop)


def _await_uvicorn_started(
    holder: dict[str, Any],
    *,
    timeout: float = 10.0,
    poll: float = 0.05,
    sleep: Any = None,
    monotonic: Any = None,
) -> bool:
    """Block until *our* uvicorn server reports it has bound and is serving.

    *holder* is the dict the server thread fills in: ``server`` (the
    ``uvicorn.Server`` once constructed), ``error`` (a startup exception, e.g. a
    bind failure), and ``done`` (set once ``serve()`` returns). Returns True only
    when ``server.started`` flips True — so a stale server squatting the
    configured port can never be mistaken for ours. Returns False on a startup
    error, when ``serve()`` finished without starting, or on timeout.
    """
    sleep = sleep or time.sleep
    monotonic = monotonic or time.monotonic
    deadline = monotonic() + timeout
    while True:
        server = holder.get("server")
        if server is not None and getattr(server, "started", False):
            return True
        if holder.get("error") is not None or holder.get("done"):
            return False
        if monotonic() >= deadline:
            return False
        sleep(poll)


def _server_deps() -> tuple[Any, Any, Any] | None:
    """Return ``(uvicorn, SSEBroadcaster, create_app)``, or None when unavailable."""
    try:
        import uvicorn  # noqa: PLC0415
    except ImportError:
        return None
    app = server_app.current()
    if app is None:
        return None
    return uvicorn, app.broadcaster, app.create_app


def _make_html_fn(app: Any, renderer: HtmlRenderer, token: str) -> Callable[..., str]:
    """Bind *renderer* to *app*'s live taxonomy, as the landing-page callable.

    Reads the taxonomy from app state on every call, so the page tracks later
    ``push_taxonomy`` updates rather than freezing the one it started with.
    """

    def html_fn(root_uri: str | None = None, full: bool = False) -> str:
        return renderer(app.state._ster[_LIT_TAXONOMY], root_uri, token, full)

    return html_fn


def _spawn_uvicorn(app: Any, host: str, port: int, uvicorn: Any) -> dict[str, Any]:
    """Run *app* under uvicorn on a daemon thread; return the thread's status holder."""
    holder: dict[str, Any] = {}
    ready = threading.Event()

    def _run() -> None:
        async def _serve_async() -> None:
            holder["loop"] = asyncio.get_running_loop()
            server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_level="warning"))
            holder["server"] = server
            ready.set()
            try:
                await server.serve()
            # A bind failure (OSError: address already in use) must be recorded for
            # the caller rather than killing this daemon thread. Deliberately not
            # BaseException: KeyboardInterrupt / SystemExit are shutdown signals and
            # must keep propagating.
            except Exception as exc:  # noqa: BLE001
                holder["error"] = exc

        asyncio.run(_serve_async())
        holder["done"] = True

    threading.Thread(target=_run, daemon=True, name="ster-api-server").start()
    ready.wait(timeout=10)
    return holder


def _bind_first_free(app: Any, host: str, ports: range, uvicorn: Any) -> tuple[Any, int] | None:
    """``(event loop, port)`` of *app* serving on the first of *ports* that could be bound, else None.

    Success only once *our* uvicorn reports started — a bare "is the port open?" probe would accept a stale server
    squatting the port.
    """
    for candidate in ports:
        holder = _spawn_uvicorn(app, host, candidate, uvicorn)
        loop = holder.get("loop")
        if loop is not None and _await_uvicorn_started(holder):
            return loop, candidate
    return None


def start_background(
    taxonomy: Any,
    file_path: Path | None = None,
    *,
    html_renderer: HtmlRenderer | None = None,
    on_change: Callable[[], None] | None = None,
    fallback_ports: int = 0,
) -> bool:
    """Start the API server on a daemon thread. True once it is actually serving.

    The configured port is tried first. When another process holds it, up to *fallback_ports* next ports are tried,
    so a second ster gets a server of its own instead of none; ``load_server_config`` then names the port bound.

    Idempotent: a second call re-publishes *taxonomy* onto the already-running
    server instead of starting a second one. If that call supplies an
    *html_renderer* and the running server has none, the renderer is attached —
    the TUI starts this server for MCP with no landing page, and opening the
    graph viewer afterwards must still get its page rather than a 501.
    """
    if _bg.app is not None:
        state = _bg.app.state._ster
        state[_LIT_TAXONOMY] = taxonomy
        warmup.start(taxonomy)
        if html_renderer is not None and state.get(_LIT_HTML_FN) is None:
            state[_LIT_HTML_FN] = _make_html_fn(_bg.app, html_renderer, state["token"])
        return True

    deps = _server_deps()
    if deps is None:
        return False
    uvicorn, sse_broadcaster, create_app = deps

    url, port = configured_server()
    host = url.split("://", 1)[-1]  # strip scheme for the bind address
    token = _load_or_create_token()
    broadcaster = sse_broadcaster()

    def save_fn(tax: Any) -> None:
        _persist_to_working_file(app.state._ster, tax)
        if on_change is not None:
            on_change()

    app = create_app(
        taxonomy,
        token,
        broadcaster,
        save_fn,
        file_path=file_path,
        viz_registry=build_registry(),
    )
    app.state._ster["broadcaster"] = broadcaster
    app.state._ster["token"] = token
    warmup.start(taxonomy)
    if html_renderer is not None:
        app.state._ster[_LIT_HTML_FN] = _make_html_fn(app, html_renderer, token)
    _bg.app, _bg.broadcaster = app, broadcaster

    bound = _bind_first_free(app, host, range(port, port + 1 + fallback_ports), uvicorn)
    if bound is None:
        _bg.reset()
        return False
    _bg.loop, _bg.port = bound
    _bg.running = True
    return True


def serve(
    file_path: Path,
    host: str | None = None,
    port: int | None = None,
    context: list[Path] | None = None,
    unlock: list[Path] | None = None,
) -> None:
    """Start the ster API server and graph viewer on an ontology file.

    *context* names files merged in, exactly as ``ster edit`` does it — same ``store.load`` call, same
    ``Taxonomy.context_file_of``, so a context entity is locked here for the same reason and by the same
    mechanism it is locked in the TUI. Only *file_path* is written, and the *unlock*ed context files.

    Blocks until the server is stopped (Ctrl-C).
    """
    from .serve_target import FileTarget

    serve_target(
        FileTarget(
            file_path, [Path(c) for c in (context or [])], [Path(u) for u in (unlock or [])]
        ),
        host,
        port,
    )


def serve_endpoint(source: Any, host: str | None = None, port: int | None = None) -> None:
    """Start the ster API server and MCP on a SPARQL endpoint kept live: nothing is copied or written.

    Blocks until the server is stopped (Ctrl-C).
    """
    from .serve_target import EndpointTarget

    serve_target(EndpointTarget(source), host, port)


def serve_target(
    target: ServeTarget,
    host: str | None = None,
    port: int | None = None,
    *,
    token: str | None = None,
) -> None:
    """Start the server on *target*: the one start-up that a file and an endpoint share.

    *token* is the bearer token to require; without one the persisted token is used (and created if absent). A
    token that is given is the caller's: it is neither written to the home folder nor printed here.
    """
    import uvicorn  # deferred — only available when ster[api] is installed

    web = server_app.current()
    if web is None:
        raise RuntimeError("ster's server app is not available here (is ster[api] installed?).")

    cfg_url, cfg_port = configured_server()
    _host = host if host is not None else cfg_url.split("://", 1)[-1]
    _port = port if port is not None else cfg_port

    given = token is not None
    token = token if token is not None else _load_or_create_token()
    taxonomy = target.load()
    broadcaster = web.broadcaster()

    # Bound through _make_html_fn, the same seam the background server uses,
    # rather than a second hand-written landing-page callable. The duplicate
    # here had fallen a parameter behind: _graph_html_response always passes
    # three (GET / and GET /viz both route through it, and /viz carries the
    # query), so every landing-page request under `ster serve` raised TypeError
    # and answered 500 before rendering anything. One binding cannot drift from
    # itself.
    _renderer = target.renderer()

    app = web.create_app(
        taxonomy,
        token,
        broadcaster,
        target.save,
        file_path=target.file_path,
        context=target.context,
        viz_registry=build_registry(),
    )
    warmup.start(taxonomy)
    # Also store broadcaster in shared state so the watcher can reach it
    app.state._ster["broadcaster"] = broadcaster  # type: ignore[attr-defined]
    if _renderer is not None:
        app.state._ster[_LIT_HTML_FN] = _make_html_fn(app, _renderer, token)  # type: ignore[attr-defined]

    def _on_startup() -> None:
        target.watch(app, asyncio.get_running_loop())

    app.router.on_startup.append(_on_startup)  # type: ignore[attr-defined]

    # Printed for the user's own terminal — the server it just started, on
    # their own machine, not a remote address.
    _local_prefix = "http://"  # NOSONAR - local-only address, not a network destination
    print("\n  ster API server")
    print(f"  Source: {target.label}")
    print(f"  URL  : {_local_prefix}{_host}:{_port}/")
    print(f"  Docs : {_local_prefix}{_host}:{_port}/docs")
    print(f"  MCP  : {_local_prefix}{_host}:{_port}/mcp   (read-only ontology context)")
    if given:
        print()
    else:
        print(f"  Token: {token}")
        print(f"  (token persisted at {token_file()})\n")

    uvicorn.run(app, host=_host, port=_port, log_level="warning")
