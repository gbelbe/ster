"""Load a graph's expensive answers in the background, and say so while that is still going on.

A large graph takes minutes to parse and count, and the first tool call used to wait for all of it in silence, so
a client timed out and retried. The server now starts that work as soon as it has a model, and a tool that would
have to wait for it answers at once with how long it has been loading.
"""

from __future__ import annotations

import json
import threading
import time
from typing import Any, Final

from . import paths

LOADING: Final = "loading"

# Never shown as finished while still loading: only ster saying it is ready ends the wait.
_PERCENT_CEILING: Final = 99

_DURATIONS_FILE = paths.cache_dir() / "warmup_durations.json"

_lock = threading.Lock()
_current: dict[str, Any] = {}


def _warm(taxonomy: Any, done: threading.Event) -> None:
    from .mcp_context import overview, vocabulary  # noqa: PLC0415

    started = time.monotonic()
    try:
        overview(taxonomy)
        vocabulary(taxonomy)
        _warm_sparql_worker(taxonomy)
        remember(taxonomy, time.monotonic() - started)
    except Exception:  # noqa: BLE001 — a tool call will report the same fault with its details
        pass
    finally:
        done.set()


def _warm_sparql_worker(taxonomy: Any) -> None:
    """Have the child process that answers run_sparql load the graph too, instead of the first query doing it."""
    from .sparql_query._sandbox import warm  # noqa: PLC0415
    from .store import full_graph_oxigraph  # noqa: PLC0415

    store = full_graph_oxigraph(taxonomy)
    if store is not None:
        warm(store)


def start(taxonomy: Any) -> None:
    """Begin warming *taxonomy* once; a model already being (or done being) warmed is left alone.

    A session whose graph stays at its endpoint has nothing to prepare here: each knowledge tool asks the endpoint
    for what it needs at its first call, with a wait of its own, and remembers it.
    """
    from .graph_source import live_endpoint_of  # noqa: PLC0415

    if live_endpoint_of(taxonomy) is not None:
        return
    with _lock:
        if _current.get("taxonomy") is taxonomy:
            return
        done = threading.Event()
        # the object itself, not its id(): a collected model's id is handed to the next one
        _current.update(taxonomy=taxonomy, done=done, since=time.monotonic())
    threading.Thread(target=_warm, args=(taxonomy, done), daemon=True, name="ster-warmup").start()


def loading_seconds(taxonomy: Any) -> int | None:
    """Whole seconds *taxonomy* has been warming, or None when it is ready (or was never asked to warm)."""
    with _lock:
        if _current.get("taxonomy") is not taxonomy or _current["done"].is_set():
            return None
        return int(time.monotonic() - _current["since"])


def loading_message(seconds: int) -> str:
    return f"ster is still loading this graph ({seconds} s so far); try again in a little while."


def _file_key(taxonomy: Any) -> str | None:
    path = getattr(taxonomy, "file_path", None)
    return str(path) if path else None


def _read_durations() -> dict[str, int]:
    try:
        stored = json.loads(_DURATIONS_FILE.read_text())
    except (OSError, ValueError):
        return {}
    return stored if isinstance(stored, dict) else {}


def remember(taxonomy: Any, seconds: float) -> None:
    """Keep how long *taxonomy*'s file took to warm, so the next load can say how long to expect.

    Best effort: an estimate is a courtesy, so a store that cannot be written is skipped, not raised.
    """
    key = _file_key(taxonomy)
    if key is None:
        return
    try:
        _DURATIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
        _DURATIONS_FILE.write_text(json.dumps({**_read_durations(), key: max(1, round(seconds))}))
    except OSError:
        pass


def _estimate(taxonomy: Any) -> int | None:
    key = _file_key(taxonomy)
    seconds = _read_durations().get(key) if key else None
    return seconds if isinstance(seconds, int) and seconds > 0 else None


def status(taxonomy: Any) -> dict[str, Any]:
    """Whether *taxonomy* is ready, and while it is not: seconds so far, and an estimate when this file was warmed
    before (its last duration, with the share of it already elapsed, held below 100 until ster says it is ready)."""
    seconds = loading_seconds(taxonomy)
    if seconds is None:
        return {"ready": True}
    estimate = _estimate(taxonomy)
    percent = None if estimate is None else min(_PERCENT_CEILING, round(100 * seconds / estimate))
    return {"ready": False, "seconds": seconds, "estimate_seconds": estimate, "percent": percent}
