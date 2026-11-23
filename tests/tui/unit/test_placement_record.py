"""Recording where a new entity is saved: the file, the notice, and the save it asks for."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from ster.model import Taxonomy
from ster.session_files import SessionFiles
from ster.tui.app._placement import _PlacementMixin

pytestmark = [pytest.mark.tui, pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

MAIN, PARTS = Path("/p/gear.ttl"), Path("/p/parts.ttl")
URI = "https://example.org/parts#Nut"
FILES = SessionFiles(MAIN, (PARTS,), (PARTS,))


def _app() -> SimpleNamespace:
    app = SimpleNamespace(tax=Taxonomy(), notices=[], saves=0, _last_edited_file=None)
    app.notify = lambda message, **options: app.notices.append((message, options))
    app._schedule_save = lambda: setattr(app, "saves", app.saves + 1)
    return app


def test_an_entity_placed_in_another_file_is_recorded_there_and_saved_and_announced() -> None:
    app = _app()

    _PlacementMixin._save_in(app, URI, PARTS, FILES)  # type: ignore[arg-type]

    assert app.tax.context_source == {URI: PARTS}
    assert app.saves == 1
    assert app.notices == [("parts.ttl will hold this new entity.", {"title": "Files"})]
    assert app._last_edited_file == PARTS


def test_an_entity_placed_in_the_main_file_needs_no_record_and_no_notice() -> None:
    app = _app()

    _PlacementMixin._save_in(app, URI, MAIN, FILES)  # type: ignore[arg-type]

    assert app.tax.context_source == {}
    assert app.saves == 0
    assert app.notices == []
    assert app._last_edited_file == MAIN
