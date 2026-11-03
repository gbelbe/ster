"""The update check is off for every test but the ones about it."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)  # noqa: V103  # pytest runs autouse fixtures by itself
def _the_update_check_is_off(request, monkeypatch):
    """Keep the run from spawning background threads that ask PyPI.

    ``tests/__init__.py`` sets ``STER_NO_UPDATE_CHECK`` for the whole run, which avoids
    non-deterministic cache updates and network noise. The tests of the check itself turn it back on.
    """
    if "update_check" in request.keywords:
        monkeypatch.delenv("STER_NO_UPDATE_CHECK")
