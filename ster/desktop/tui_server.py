"""Serves the terminal UI to a browser page: runs as a child process, so closing the window can end it.

``python -m ster.desktop.tui_server <folder> <port> <command>``. It takes the stock textual-serve page and turns
the browser's context menu off, so a right click reaches the terminal UI instead of opening a browser menu.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

HOST = "127.0.0.1"  # NOSONAR - the terminal UI is served to this machine only
PAGE = "app_index.html"
NO_BROWSER_MENU = (
    "<script>document.addEventListener('contextmenu', e => e.preventDefault());</script>"
)


def templates_without_browser_menu() -> Path:
    """A folder holding textual-serve's page with the browser's own right-click menu disabled."""
    import textual_serve  # noqa: PLC0415  # the optional `desktop` extra

    stock = Path(textual_serve.__file__).parent / "templates" / PAGE
    folder = Path(tempfile.mkdtemp(prefix="ster-serve-"))
    page = stock.read_text(encoding="utf-8").replace("</body>", NO_BROWSER_MENU + "\n</body>")
    (folder / PAGE).write_text(page, encoding="utf-8")
    return folder


def main(argv: list[str]) -> None:
    folder, port, command = argv
    from textual_serve.server import Server  # noqa: PLC0415  # the optional `desktop` extra

    os.chdir(folder)
    Server(
        command,
        host=HOST,
        port=int(port),
        title="ster",
        templates_path=templates_without_browser_menu(),
    ).serve()


if __name__ == "__main__":
    main(sys.argv[1:])
