"""The app the server runs comes from where the composition root says, and only when it is asked for."""

from __future__ import annotations

import pytest

from ster import server_app
from ster.server_app import ServerApp

MAKE_APP = "make-app"
MAKE_BROADCASTER = "make-broadcaster"


@pytest.fixture(autouse=True)  # noqa: V103  # pytest runs autouse fixtures by itself
def _nothing_installed():
    previous = server_app._loader
    server_app._loader = None
    yield
    server_app._loader = previous


def test_without_an_installed_loader_there_is_no_app():
    assert server_app.current() is None


def test_the_installed_loader_gives_the_app():
    app = ServerApp(MAKE_APP, MAKE_BROADCASTER)
    server_app.install(lambda: app)
    assert server_app.current() is app


def test_the_loader_runs_when_the_app_is_asked_for_not_when_it_is_installed():
    calls = []

    def loader():
        calls.append("loaded")
        return ServerApp(MAKE_APP, MAKE_BROADCASTER)

    server_app.install(loader)
    assert calls == []
    server_app.current()
    assert calls == ["loaded"]


def test_an_app_whose_dependencies_are_missing_is_no_app():
    def loader():
        raise ImportError("no fastapi")

    server_app.install(loader)
    assert server_app.current() is None


def test_a_loader_that_fails_for_another_reason_is_not_hidden():
    def loader():
        raise ValueError("a bug")

    server_app.install(loader)
    with pytest.raises(ValueError, match="a bug"):
        server_app.current()
