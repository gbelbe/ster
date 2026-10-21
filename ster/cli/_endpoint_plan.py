"""Choosing how much of an endpoint to read: the probe's findings, the estimates, and what fits this machine."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime

from ..display import console
from ..endpoint_cache import SavedCopy, age_text, delta_text
from ..endpoint_probe import (
    Connection,
    EndpointInfo,
    Offer,
    available_memory,
    full_offer,
    human_bytes,
    human_seconds,
    limit_for_seconds,
    max_triples_for_memory,
    offer,
    preview_offer,
    probe,
)
from ..sparql_endpoint import EndpointError, EndpointSource

_GRAPHS_SHOWN = 5
_DEFAULT_WAIT_S = 60
_LONGEST_COMFORTABLE_S = 120  # "everything" is the default answer only when it loads within this
_Ask = Callable[..., str]
_SAVED = "saved"


def summary(source: EndpointSource, info: EndpointInfo) -> list[str]:
    """What the endpoint said about itself, one line each."""
    where = f"graph <{source.graph}>" if source.graph else "the default graph"
    lines = [
        f"[bold]{source.shown}[/bold] — "
        + (f"{info.triples:,} triples in {where}" if info.triples is not None else "size unknown")
    ]
    if info.graphs:
        lines.append(f"{len(info.graphs)}+ named graphs, the biggest:")
        lines += [f"    {count:>10,}  {iri}" for iri, count in info.graphs[:_GRAPHS_SHOWN]]
    elif info.triples is not None:
        lines.append("no named graphs")
    lines += [f"[dim]{note}[/dim]" for note in info.notes]
    return lines


def describe(label: str, made: Offer, available: int | None) -> str:
    """One option: what it reads, how long it takes, how much memory it needs, and whether that fits."""
    text = (
        f"{label}: {made.limit:,} triples, {human_seconds(made.cost.seconds)}, "
        f"{human_bytes(made.cost.memory_bytes)} of memory"
    )
    if made.fits:
        return text
    assert available is not None  # an offer only fails to fit against a known amount
    return (
        f"[red]{text} — more than this machine can spare ({human_bytes(available)} available, "
        f"at most {max_triples_for_memory(available):,} triples fit)[/red]"
    )


def _say_options(info: EndpointInfo, available: int | None) -> tuple[Offer, Offer | None]:
    preview, full = preview_offer(info, available), full_offer(info, available)
    console.print(f"  [bold]preview[/bold]  {describe('a quick look', preview, available)}")
    if full is not None:
        console.print(f"  [bold]all[/bold]      {describe('everything', full, available)}")
    console.print("  [bold]time[/bold]     as much as loads in a time you choose")
    console.print("  [bold]limit[/bold]    a number of triples of your own")
    if available is None:
        console.print(
            "[dim]This machine's free memory is unknown: only the estimates are shown.[/dim]"
        )
    return preview, full


def _default_choice(preview: Offer, full: Offer | None) -> str:
    if full is not None and full.fits and full.cost.seconds <= _LONGEST_COMFORTABLE_S:
        return "all"
    return "preview"


@dataclass(frozen=True)
class _Menu:
    """What the reading menu knows: the endpoint, the memory to spare, how to ask, and the offers made."""

    info: EndpointInfo
    available: int | None
    ask_text: _Ask
    saved: int
    preview: Offer
    full: Offer | None


def choose_limit(info: EndpointInfo, available: int | None, ask_text: _Ask, saved: int) -> int:
    """Ask how much to read, offering a preview, everything, a time budget or a number; never more than fits."""
    preview, full = _say_options(info, available)
    choices = ["preview", *(["all"] if full is not None else []), "time", "limit"]
    while True:
        choice = ask_text("Read", choices=choices, default=_default_choice(preview, full))
        picked = _pick(choice, _Menu(info, available, ask_text, saved, preview, full))
        if picked is not None and picked.fits:
            return picked.limit
        if picked is not None:
            console.print(f"[red]{describe('That', picked, available)}[/red]")


def choose_live(ask_text: _Ask) -> bool:
    """True to open the endpoint live (queries go to it, nothing is copied), False to load a copy.

    Asked before anything is counted, so live is the default: only a copy needs to know the size.
    """
    answer = ask_text(
        "Stay [bold]live[/bold], or load a [bold]copy[/bold] into memory? Live: nothing is copied, "
        "queries go to the endpoint and the tree shows the schema only",
        choices=["live", "copy"],
        default="live",
    )
    return answer == "live"


def connection_line(source: EndpointSource, connection: Connection) -> str:
    """What the first question showed, in one line."""
    if connection.note:
        return f"[yellow]{source.shown} — {connection.note}[/yellow]"
    who = f" as {source.login}" if source.login else ""
    if connection.has_data:
        return f"Connected to [bold]{source.shown}[/bold]{who}."
    return f"[yellow]Connected to {source.shown}{who}, but its default graph is empty.[/yellow]"


def _pick(choice: str, menu: _Menu) -> Offer | None:
    if choice == "preview":
        return menu.preview
    if choice == "all":
        return menu.full
    if choice == "time":
        return _by_time(menu.info, menu.available, menu.ask_text)
    return _by_number(menu.info, menu.available, menu.ask_text, menu.saved)


def _by_time(info: EndpointInfo, available: int | None, ask_text: _Ask) -> Offer | None:
    try:
        seconds = float(ask_text("How many seconds can you wait", default=str(_DEFAULT_WAIT_S)))
    except ValueError:
        console.print("[red]A number of seconds, please.[/red]")
        return None
    limit = limit_for_seconds(seconds)
    if info.triples is not None:
        limit = min(limit, info.triples)
    made = offer(limit, available)
    if available is not None and not made.fits:
        made = offer(max(max_triples_for_memory(available), 1), available)
        console.print("[dim]Held back to what the machine's memory allows.[/dim]")
    return made


def _by_number(
    info: EndpointInfo, available: int | None, ask_text: _Ask, saved: int
) -> Offer | None:
    try:
        limit = int(ask_text("Row limit", default=str(saved)).replace(",", "").strip())
    except ValueError:
        console.print("[red]The row limit must be a whole number.[/red]")
        return None
    if limit < 1:
        console.print("[red]The row limit must be at least 1.[/red]")
        return None
    return offer(limit if info.triples is None else min(limit, info.triples), available)


def ensure_fits(source: EndpointSource) -> None:
    """Refuse to read more than this machine has room for, before reading it (``EndpointError`` says how much would).

    The limit alone is only an upper bound (the endpoint may hold less), so the endpoint is counted before refusing.
    Nothing is checked when the memory is unknown or the read is a custom query, whose size nobody can know.
    """
    available = available_memory()
    if (
        available is None
        or source.live
        or not source.limited
        or offer(source.limit, available).fits
    ):
        return
    try:
        info = probe(source)
    except EndpointError:
        return  # the read itself will say what is wrong
    size = source.limit if info.triples is None else min(source.limit, info.triples)
    if offer(size, available).fits:
        return
    raise EndpointError(
        f"Reading {size:,} triples needs about {human_bytes(offer(size, available).cost.memory_bytes)} "
        f"of memory and this machine has {human_bytes(available)} to spare: "
        f"lower --limit to at most {max_triples_for_memory(available):,}."
    )


def inspect(source: EndpointSource) -> None:
    """Print what the endpoint holds and what reading it would cost, and read nothing."""
    info = probe(source)
    available = available_memory()
    for line in summary(source, info):
        console.print(line)
    console.print()
    _say_options(info, available)


def graph_scope(
    source: EndpointSource, info: EndpointInfo, graph: str
) -> tuple[EndpointSource, EndpointInfo]:
    """*source* narrowed to the named *graph*, with that graph's own size when the probe listed it."""
    narrowed = replace(source, graph=graph)
    size = dict(info.graphs).get(graph)
    return narrowed, EndpointInfo(
        size, notes=() if size is not None else ("That graph's size is unknown.",)
    )


def expected_triples(source: EndpointSource, info: EndpointInfo) -> int | None:
    """How many triples reading *source* should give now: its limit at most, None when that cannot be known.

    A query of the reader's own has no size the endpoint's count could stand for.
    """
    if not source.limited or info.triples is None:
        return None
    return min(source.limit, info.triples)


def choose_saved(
    copy: SavedCopy, expected: int | None, ask_text: _Ask, now: datetime | None = None
) -> bool:
    """Say how old the saved copy is and how the endpoint's size has moved; True to load the copy, False to fetch.

    Only the size can be compared (a SPARQL endpoint cannot say what changed), so equal sizes do not prove equal
    content; fetching again is how to be sure.
    """
    age = age_text(copy.fetched_at, now or datetime.now(UTC))
    cut = " (a preview: the limit cut it short)" if copy.truncated else ""
    console.print(f"[bold]A saved copy from {age} ago[/bold]: {copy.triples:,} triples{cut}.")
    console.print(delta_text(expected, copy.triples))
    answer = ask_text(
        "Load the [bold]saved[/bold] copy, or [bold]fetch[/bold] it again?",
        choices=[_SAVED, "fetch"],
        default=_SAVED,
    )
    return answer == _SAVED
