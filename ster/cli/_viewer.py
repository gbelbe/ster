"""Opens the Textual viewer for a taxonomy file, wiring in git tracking."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import TYPE_CHECKING

from .. import ask, store
from ..display import console
from ..model import Taxonomy

if TYPE_CHECKING:
    from ..git.manager import GitManager

from . import _app, _editor, _export, _rdfxml, _state
from ._exit import ExitCode

# ──────────────────────────── viewer helper ──────────────────────────────────


def _prewarm_lint(path: Path) -> None:
    """Compute and cache semanticlint before opening the browser, best-effort."""
    try:
        from ..plugins import semanticlint

        if not semanticlint.is_active():
            return
        from ..plugins.semanticlint import config, lint_cache
        from ..plugins.semanticlint.runner import lint_overview

        cfg_hash = lint_cache.config_hash(config.load_config())
        if lint_cache.get_cached(path, cfg_hash) is not None:
            return
        with console.status(f"Checking {path.name}…"):
            lint_cache.get_or_compute(path, cfg_hash, compute=lambda: lint_overview(path))
    except Exception:  # noqa: BLE001 — pre-warming must never block opening the file
        pass


def _start_git_fetch(gm: GitManager) -> threading.Event | None:
    """Prepare configured git and fetch remote changes in the background."""
    if not gm.is_enabled():
        return None
    if not gm.is_configured():
        gm.setup()
    if not gm.is_configured():
        return None

    gm.record_head()
    fetch_event = threading.Event()

    def _do_fetch() -> None:
        try:
            gm.fetch_remote()
        except Exception:
            pass
        finally:
            fetch_event.set()

    threading.Thread(target=_do_fetch, daemon=True).start()
    return fetch_event


# How long closing the viewer waits for the fetch started when it opened. The fetch has had the
# whole session; if it is not done by now the remote is slow or gone, and a person waiting at a
# prompt should not be the one to pay for that. Checking for remote changes is a courtesy at this
# point, so it is skipped, said so, and left for the next time the file is opened.
_FETCH_WAIT_S = 4.0


def _finish_configured_git(gm: GitManager, fetch_event: threading.Event | None) -> None:
    """Pull fetched changes and push the viewer's edits."""
    from ..git.manager import render_diff

    if fetch_event is not None and not fetch_event.is_set():
        with console.status("Waiting for the remote…"):
            fetched = fetch_event.wait(timeout=_FETCH_WAIT_S)
        if not fetched:
            console.print(
                "[dim]The remote is slow to answer: not checked for changes this time.[/dim]"
            )
            fetch_event = None
    if fetch_event is not None:
        diff = gm.check_and_pull()
        if diff:
            console.print("\n[bold]Changes pulled from remote:[/bold]")
            render_diff(diff)
            console.print()
    try:
        gm.commit_and_push()
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        console.print(f"\n[red]Commit error:[/red] {exc}")


def _offer_git_tracking(gm: GitManager, taxonomy: Taxonomy, taxonomy_file: Path) -> None:
    """Offer to configure git after viewing an otherwise unconfigured taxonomy."""
    try:
        want_git = ask.confirm("\nAdd taxonomy to git repository?", default=False)
    except (KeyboardInterrupt, EOFError):
        want_git = False
    if want_git:
        gm.setup()
        if gm.is_configured():
            msg = _export._make_taxonomy_commit_msg(taxonomy, taxonomy_file)
            gm.commit_new_taxonomy(msg)


def _handle_viewer_git(
    gm: GitManager,
    taxonomy: Taxonomy,
    taxonomy_file: Path,
    fetch_event: threading.Event | None,
) -> None:
    """Complete the git flow after the viewer closes."""
    if not gm.is_enabled():
        return
    if gm.is_configured():
        _finish_configured_git(gm, fetch_event)
        return
    _offer_git_tracking(gm, taxonomy, taxonomy_file)


def _is_interactive_terminal() -> bool:
    """True when both halves of the console are a real terminal.

    Either half being a pipe is enough to break Textual's input driver, so this
    deliberately requires both rather than stdin alone.
    """
    import sys

    return sys.stdin.isatty() and sys.stdout.isatty()


def _require_interactive_terminal() -> None:
    """Refuse, with the reason, to start the viewer where it would spin without end."""
    if _is_interactive_terminal():
        return
    _app.err.print(
        "[red]The viewer needs an interactive terminal.[/red] "
        "Run ster directly instead of through a pipe, "
        "or use a non-interactive command such as [bold]ster show --help[/bold]."
    )
    # SystemExit, not typer.Exit: the home-screen loop reads typer.Exit as
    # "quit", which would turn this refusal back into a successful exit 0.
    raise SystemExit(ExitCode.USAGE)


def open_chooser_if_nothing_to_open(file: Path | None, lang: str, *, print_only: bool) -> bool:
    """``ster show`` with no file to open: let the person choose in the editor. True when it did.

    Only where a person can answer: a named file, a printing mode or a pipe keep their usual way, which
    for a missing file is the error that says to pass one.
    """
    from . import _file_picker

    if file is not None or print_only or not _is_interactive_terminal():
        return False
    if not _file_picker.nothing_to_open():
        return False
    _open_viewer_choosing(lang)
    return True


def _open_viewer_choosing(lang: str) -> None:
    """Open the editor asking which files to open, and handle git on the one that was chosen."""
    from ..git.manager import GitManager
    from ..plugins.semanticlint.commit_check import SemanticlintCommitCheck

    taxonomy = _editor.current().open_file(None, lang=lang)
    if taxonomy is None or taxonomy.file_path is None:
        return
    chosen = taxonomy.file_path
    gm = GitManager(chosen, commit_check=SemanticlintCommitCheck())
    _handle_viewer_git(gm, taxonomy, chosen, None)


def _open_viewer(taxonomy_file: Path, lang: str = "en", context: list[Path] | None = None) -> None:
    """Open the New-TUI for *taxonomy_file* (``ster show``) and handle git on exit.

    *context* names files merged in read-only, so the connected graph is on
    screen while only *taxonomy_file* can be edited.
    """
    from ..git.manager import GitManager
    from ..plugins.semanticlint.commit_check import SemanticlintCommitCheck

    # Without a terminal the Textual _app.app spins its event loop at ~100% CPU and
    # never exits: the input driver selects on a non-tty stdin that stays readable
    # at EOF, and no quit ever arrives. `ster` in a pipeline hung there until
    # killed, so refuse the launch and say why.
    _require_interactive_terminal()

    _prewarm_lint(taxonomy_file)
    pre_hash = store.file_hash(taxonomy_file) if _state.converted_from else ""
    gm = GitManager(taxonomy_file, commit_check=SemanticlintCommitCheck())
    fetch_event = _start_git_fetch(gm)
    taxonomy = _editor.current().open_file(
        taxonomy_file, source=taxonomy_file.name, lang=lang, context=context
    )
    if taxonomy is None:
        return

    _handle_viewer_git(gm, taxonomy, taxonomy_file, fetch_event)
    if _state.converted_from:
        _rdfxml._maybe_backconvert(taxonomy_file, pre_hash, _state.converted_from)
