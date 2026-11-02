"""The web app for a test that starts a server: the one the composition root installs."""

from __future__ import annotations

import pytest

from ster import server_app


@pytest.fixture  # noqa: V103  # a test asks for it by name
def web_app():
    """Install the real app, as ``ster.cli`` does at start-up; the root conftest takes it away after."""
    from ster.cli._app import load_server_app

    server_app.install(load_server_app)
