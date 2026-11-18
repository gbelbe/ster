"""The terminal UI as the command line's editor: the adapter of :class:`~ster.core.ports.EditorLauncher`.

Each method imports what it opens when it is called, so building the launcher loads no Textual.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..model import Taxonomy


class TuiEditor:
    """Opens the Textual editor, the endpoint browser and the history screen."""

    def open_file(
        self,
        path: Path | None,
        source: str | None = None,
        lang: str = "en",
        context: list[Path] | None = None,
    ) -> Taxonomy | None:
        from ._launch import launch_file

        return launch_file(path, source=source, lang=lang, context=context)

    def open_endpoint(self, source: Any, lang: str = "en") -> None:
        from ._launch import launch_endpoint

        launch_endpoint(source, lang=lang)

    def open_history(self, history: Any) -> None:
        from .plugins.semanticdiff_ui.screen import run_history

        run_history(history)
