"""What an endpoint holds and what reading it would cost, asked before reading it.

A SPARQL endpoint can hold millions of triples, and ster loads what it reads into memory: the model, a store for
queries, a graph for the vocabulary and a child process for ``run_sparql``. Reading blind either cuts the data short
without saying how much, or runs the machine out of memory halfway through. :func:`probe` asks the endpoint how many
triples it has and which named graphs, in about a second; :func:`estimate` turns a number of triples into a time and
a memory need; :func:`available_memory` says what the machine has left. The menu uses them to offer a quick preview
or the whole graph, and to refuse what would not fit.

The estimates are measured, not guessed: on a 16 GB laptop reading a 228 761-triple endpoint, load plus warm-up took
35 s and the whole application held 1 030 MB (50 000 triples: 9 s and 325 MB), i.e. about 120 MB plus 4 KB and 0.15 ms
per triple. Time depends on the network and the server, so it is an order of magnitude; memory is steadier, and the
estimate keeps a margin.
"""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from .sparql_endpoint import (
    EndpointError,
    EndpointSource,
    EndpointTimeout,
    NotRdfError,
    select,
)
from .sparql_endpoint import query as run_query

_KB: Final = 1024
_MB: Final = 1024 * _KB

PROBE_TIMEOUT_S: Final = (
    15.0  # a probe fails fast: it must not make opening an endpoint feel slower than reading it
)
_SECONDS_PER_MINUTE: Final = 60
PREVIEW_TRIPLES: Final = 20_000
FIXED_MEMORY: Final = 120 * _MB
MEMORY_PER_TRIPLE: Final = 4.5 * _KB  # measured 4.0-4.6 KB for the whole application, with a margin
SAFE_SHARE: Final = (
    0.6  # of the memory available: the rest is for the machine, the browser, ster's other work
)
FIXED_SECONDS: Final = 2.0
SECONDS_PER_TRIPLE: Final = 0.00015
_GRAPHS_SHOWN: Final = 20


@dataclass(frozen=True)
class Cost:
    """What loading some triples takes: seconds (an order of magnitude) and bytes of memory."""

    seconds: float
    memory_bytes: int


@dataclass(frozen=True)
class EndpointInfo:
    """What the endpoint says about itself. ``triples`` is None when it could not be counted in time;
    ``graphs`` are the named graphs with their triple counts, biggest first (empty: none, or not asked in time)."""

    triples: int | None
    graphs: tuple[tuple[str, int], ...] = ()
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Connection:
    """What a first, cheap question showed: ``has_data`` is True or False once the endpoint answered, and None
    when it could not be told (``note`` says why). Unreachable or refused is not a Connection: it raises."""

    has_data: bool | None
    note: str | None = None


@dataclass(frozen=True)
class Offer:
    """Reading *limit* triples: what it costs and whether the machine has room for it."""

    limit: int
    cost: Cost
    fits: bool


def estimate(triples: int) -> Cost:
    """The time and memory of loading *triples* triples, from the measurements in the module's docstring."""
    return Cost(
        seconds=FIXED_SECONDS + triples * SECONDS_PER_TRIPLE,
        memory_bytes=int(FIXED_MEMORY + triples * MEMORY_PER_TRIPLE),
    )


def max_triples_for_memory(available: int) -> int:
    """The most triples that fit in *available* bytes without passing :data:`SAFE_SHARE` of it."""
    return max(0, int((available * SAFE_SHARE - FIXED_MEMORY) / MEMORY_PER_TRIPLE))


def limit_for_seconds(seconds: float) -> int:
    """How many triples load in about *seconds* (at least one)."""
    return max(1, int((seconds - FIXED_SECONDS) / SECONDS_PER_TRIPLE))


def offer(limit: int, available: int | None) -> Offer:
    """Reading *limit* triples, and whether that fits *available* bytes (it does when memory is unknown)."""
    cost = estimate(limit)
    fits = available is None or cost.memory_bytes <= available * SAFE_SHARE
    return Offer(limit, cost, fits)


def preview_offer(info: EndpointInfo, available: int | None) -> Offer:
    """A quick look: :data:`PREVIEW_TRIPLES` triples, or the whole graph when it is smaller."""
    size = PREVIEW_TRIPLES if info.triples is None else min(PREVIEW_TRIPLES, info.triples)
    return offer(max(size, 1), available)


def full_offer(info: EndpointInfo, available: int | None) -> Offer | None:
    """Reading everything, or None when the endpoint could not say how much there is."""
    return None if not info.triples else offer(info.triples, available)


def check_connection(source: EndpointSource, timeout: float = PROBE_TIMEOUT_S) -> Connection:
    """Ask *source* whether it holds anything: one ``ASK``, which a store answers at its first triple.

    It crosses the network, the TLS handshake and the login, and costs the same on any size of graph, so it can
    come before the choice of how to read. Unreachable or refused raises :class:`EndpointError`; an endpoint that
    is slow, or does not answer an ``ASK`` in SPARQL results, is reported as not told, so it can still be opened.
    """
    try:
        answer = run_query(source, "ASK { ?s ?p ?o }", timeout)
    except EndpointTimeout:
        return Connection(None, f"The endpoint did not answer within {timeout:g} s.")
    except NotRdfError:
        return Connection(None, "The endpoint did not answer an ASK query: reading may still work.")
    return Connection(bool(answer.boolean))


def ping(source: EndpointSource, timeout: float = PROBE_TIMEOUT_S) -> None:
    """Ask *source* a question that reads no data (``ASK {}``): is anything there to talk to, and does it let us in?

    Unreachable, refused or erroring raises :class:`EndpointError` like a read would; a slow endpoint, or one that
    does not answer in SPARQL results, is let through. Where :func:`check_connection` asks whether the graph holds
    anything, which a federation or a virtual graph can only answer by going to its sources, this asks only whether
    the endpoint answers, which costs the same everywhere.
    """
    try:
        run_query(source, "ASK {}", timeout)
    except (EndpointTimeout, NotRdfError):
        return


def probe(source: EndpointSource, timeout: float = PROBE_TIMEOUT_S) -> EndpointInfo:
    """Ask *source* how many triples it holds (in the graph asked for) and which named graphs it has.

    Unreachable or refused raises :class:`EndpointError`, like a read would. Slow, or an endpoint that does not
    answer a count the way a probe asks, does not: the size is reported as unknown, so a huge or unusual endpoint
    can still be opened.
    """
    if source.query is not None:
        return EndpointInfo(None, notes=("A custom query: its size cannot be known beforehand.",))
    scope = f"GRAPH <{source.graph}> {{ ?s ?p ?o }}" if source.graph else "?s ?p ?o"
    notes: list[str] = []
    try:
        rows = select(source, f"SELECT (COUNT(*) AS ?n) WHERE {{ {scope} }}", timeout)
        triples: int | None = int(rows[0]["n"])
    except EndpointTimeout:
        triples = None
        notes.append(f"The endpoint did not count its triples within {timeout:g} s.")
    except NotRdfError:  # it may only answer CONSTRUCT, or not in JSON: reading can still work
        triples = None
        notes.append("The endpoint did not answer a count query: its size is unknown.")
    except (IndexError, KeyError, ValueError):
        triples = None
        notes.append("The endpoint did not give a usable triple count.")
    return EndpointInfo(triples, _named_graphs(source, timeout, notes), tuple(notes))


def _named_graphs(
    source: EndpointSource, timeout: float, notes: list[str]
) -> tuple[tuple[str, int], ...]:
    """The named graphs with their sizes, biggest first; none (and a note) when the endpoint could not say."""
    query = (
        "SELECT ?g (COUNT(*) AS ?n) WHERE { GRAPH ?g { ?s ?p ?o } } "
        f"GROUP BY ?g ORDER BY DESC(?n) LIMIT {_GRAPHS_SHOWN}"
    )
    try:
        return tuple((row["g"], int(row["n"])) for row in select(source, query, timeout))
    except (EndpointError, KeyError, ValueError):
        notes.append("The named graphs could not be listed.")
        return ()


# ── what the machine has ──────────────────────────────────────────────────────


def available_memory() -> int | None:
    """Bytes of memory a new process could use without pushing the machine to swap, or None when unknown.

    Best effort per platform (``/proc/meminfo`` on Linux, ``vm_stat`` on macOS, the Win32 API on Windows).
    """
    try:
        if sys.platform.startswith("linux"):
            return _linux_available()
        if sys.platform == "darwin":
            return _macos_available()
        if sys.platform == "win32":
            return _windows_available()
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


def _linux_available() -> int | None:
    for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) * _KB
    return None


def _macos_available() -> int | None:
    out = subprocess.run(["vm_stat"], capture_output=True, text=True, check=True, timeout=5).stdout
    page = int(out.split("page size of")[1].split("bytes")[0])
    pages = {
        label: int(value.strip().rstrip("."))
        for label, _, value in (line.partition(":") for line in out.splitlines()[1:])
        if value.strip().rstrip(".").isdigit()
    }
    reclaimable = ("Pages free", "Pages inactive", "Pages speculative", "Pages purgeable")
    return page * sum(pages.get(label, 0) for label in reclaimable)


def _windows_available() -> int | None:
    import ctypes  # noqa: PLC0415

    class _Status(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    status = _Status()
    status.dwLength = ctypes.sizeof(_Status)  # noqa: V101 - read by Windows
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))  # type: ignore[attr-defined]
    return int(status.ullAvailPhys)


# ── saying it ─────────────────────────────────────────────────────────────────


def human_bytes(count: float) -> str:
    """``count`` as MB or GB, one decimal for GB."""
    return f"{count / (1024 * _MB):.1f} GB" if count >= 1024 * _MB else f"{count / _MB:.0f} MB"


def human_seconds(seconds: float) -> str:
    """About how long: ``~5 s``, ``~40 s``, ``~3 min``."""
    if seconds < _SECONDS_PER_MINUTE:
        return f"~{max(round(seconds / 5) * 5, 5):.0f} s"
    return f"~{seconds / _SECONDS_PER_MINUTE:.0f} min"
