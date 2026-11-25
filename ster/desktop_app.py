"""The desktop app as one program: the window, and the terminal UI and its page server it starts as children.

A built app is a single executable, so the children are this same program started with a flag. Run from source
(``python -m ster.desktop_app``) it starts itself the same way, so the path a built app takes is the path the
tests take. Part of the composition root: it names the adapters and the commands, which no front-end may.
"""

from __future__ import annotations

import sys
from pathlib import Path

from . import compose, host_link, server_settings

SERVE_TUI = "--serve-tui"
TUI = "--tui"
SMOKE = "--smoke"
AGENT_PAGE = "--agent-page"  # the talk-to-graph page, which a built app starts as itself (agent_app.launcher.FROZEN_ROLE)
HOME = Path("~").expanduser()  # the folder a launch from the dock or the start menu opens in


def program_command() -> tuple[str, ...]:
    """The command that starts this program again: the built executable itself, or this module under Python."""
    if getattr(sys, "frozen", False):
        return (sys.executable,)
    return (sys.executable, "-m", "ster.desktop_app")


def run(folder: Path, window) -> None:  # type: ignore[no-untyped-def]
    """Show *window* on the terminal UI started in *folder*, with the views it opens as tabs."""
    from .desktop import launcher  # noqa: PLC0415  # the desktop and its optional extra load only when asked for

    start = program_command()
    tui_command = " ".join(f'"{part}"' for part in (*start, TUI))
    launcher.run(
        launcher.Program(
            tui_command, (*start, SERVE_TUI), host_link.ENV, server_settings.SERVER_PORT_ENV
        ),
        folder,
        window,
    )


def main(argv: list[str]) -> None:
    """Run the role *argv* asks for; with none, open the window on the home folder."""
    role = argv[:1]
    if role == [SERVE_TUI]:
        from .desktop import tui_server  # noqa: PLC0415

        tui_server.main(argv[1:])
    elif role == [TUI]:
        from .tui._launch import launch_file  # noqa: PLC0415

        compose.wire()
        launch_file(None, source="ontology")
    elif role == [AGENT_PAGE]:
        from agent_app.cli import main as agent_page  # noqa: PLC0415

        sys.exit(agent_page(argv[1:]))
    elif role == [SMOKE]:
        from .desktop.smoke import SmokeWindow  # noqa: PLC0415

        run(HOME, SmokeWindow(print))
    else:
        from .desktop.window import NativeWindow  # noqa: PLC0415

        run(HOME, NativeWindow())


if __name__ == "__main__":
    main(sys.argv[1:])
