"""Switching the running session to a SPARQL endpoint (File ▸ Open endpoint…), and back to a file.

The form (:class:`~ster.tui.endpoint_modal.EndpointModal`) only asks whether the choice can be opened; this mixin
reads the endpoint off the UI thread, in the order "Open file…" keeps: a pending edit is saved first, the new model
is read next, and only then does it replace the old one. An endpoint session has no file, so it is read-only; it
is the same session a start on ``--endpoint`` gives, loader included, so ``R`` fetches it again.
"""

from __future__ import annotations

from functools import partial
from pathlib import Path
from typing import Final

from ster import graph_origin
from ster.core.ports import SourceLoader
from ster.model import Taxonomy

from .. import data, detail, endpoints
from ..endpoint_modal import EndpointModal
from ..endpoints import EndpointChoice, EndpointRefused
from ._state import _AppState

_SWITCH: Final = (
    "switch"  # the activity shown while the endpoint is read, shared with the file switch
)
_WARNING: Final = "warning"
_ERROR: Final = "error"


def _publish(taxonomy: Taxonomy) -> None:
    """Tell the graph, map and timeline servers about the new model; best-effort, like a re-fetch."""
    try:
        from ster.tui.viewer_server import current  # noqa: PLC0415

        current().push_taxonomy(taxonomy)
    except Exception:  # noqa: BLE001  # a view of the old data is not worth failing the switch for
        pass


class _OpenEndpointMixin(_AppState):
    """Mixin: the ``Open endpoint…`` action, and leaving an endpoint session for a file."""

    def action_open_endpoint(self) -> None:
        """Ask which endpoint to open (File ▸ Open endpoint…), whatever the session reads now."""
        adapter = endpoints.current()
        self.push_screen(EndpointModal(adapter.recent(), adapter.refusal), self._on_endpoint_chosen)

    def _on_endpoint_chosen(self, choice: EndpointChoice | None) -> None:
        if choice is None:
            return
        self.run_worker(
            partial(self._open_endpoint_worker, choice),
            thread=True,
            exclusive=True,
            group="working-file-switch",
            name="ster-open-endpoint",
        )

    def _open_endpoint_worker(self, choice: EndpointChoice) -> None:
        """Save the pending edit, read the endpoint, then hand the model to the UI thread; a failure keeps the session."""
        try:
            loader, shown = endpoints.current().session(choice)
        except EndpointRefused as exc:
            self.call_from_thread(self.notify, str(exc), severity=_WARNING)
            return
        self.call_from_thread(self._begin_activity, _SWITCH, f"Opening {shown}")
        try:
            self._flush_save()
            taxonomy, notice = loader(None)
            index = data.individual_index(taxonomy, self.lang)
        except Exception as exc:  # noqa: BLE001  # whatever the endpoint did, the session on screen stays
            self.call_from_thread(self.notify, f"Could not open {shown}: {exc}", severity=_ERROR)
            return
        finally:
            self.call_from_thread(self._end_activity, _SWITCH)
        self.call_from_thread(self._apply_endpoint, taxonomy, index, loader, shown, notice)

    def _apply_endpoint(
        self,
        taxonomy: Taxonomy,
        index: tuple[dict[str, list[str]], list[str]],
        loader: SourceLoader,
        shown: str,
        notice: str | None,
    ) -> None:
        """Make the endpoint's model the session: no file, no context, nothing to save, nothing to watch."""
        self._install_working_file(
            taxonomy, None, None
        )  # the model, no file and no context, as a pair
        self._loader = loader
        self.source = shown
        self._unlocked_files = []
        self._service = self._make_service(taxonomy, None)
        self._stop_file_watch()
        self._individuals_by_class, self._untyped_individuals = index
        self._navigation_index_built = True
        self._refresh_for_new_model()
        self._refresh_working_file_chip()
        self._show(detail.OVERVIEW_URI)
        _publish(taxonomy)
        self.notify(
            f"Opened {shown}. {notice}" if notice else f"Opened {shown}.",
            severity=_WARNING if notice else "information",
        )

    def _leave_endpoint(self, editable: Path) -> None:
        """A file is replacing an endpoint session: forget the endpoint it came from, and watch the file again."""
        self._loader = None
        graph_origin.set_origin(None)  # a session with no origin is a file session
        self.source = editable.name
