"""No test opens a real server socket unless it is about a server; the TUI talks to a viewer server through the port."""

from __future__ import annotations

import pytest

from ster import server_app


@pytest.fixture(autouse=True)  # noqa: V103  # pytest runs autouse fixtures by itself
def _no_background_api_server(request, monkeypatch):
    """Keep unit tests off the network — the TUI opens a real socket otherwise.

    Opening a file makes OntologyApp start the MCP context server on a daemon
    thread, and that binds the *configured* port — 8765 by default. Under
    ``-n auto`` every TUI test races for it: the worker that loses gets
    "address already in use", the app never reaches ready, and the failure
    surfaces somewhere unrelated as a missing widget. It cost a red CI run on a
    branch whose tree was byte-identical to a green one.

    No unit test needs that socket. Returning False is the documented
    best-effort path — "no MCP this session" — which must never stop the editor
    opening, so this exercises a real code path rather than faking one. Tests
    marked ``integration`` are left alone, as are the modules whose subject *is*
    the server: they are the ones that mean it.
    """
    if "integration" in request.keywords or "server_own" in request.keywords:
        return

    from ster import api_server

    monkeypatch.setattr(api_server, "start_background", lambda *args, **kwargs: False)  # noqa: V107  # the stand-in takes the call's own arguments


@pytest.fixture(autouse=True)  # noqa: V103  # pytest runs autouse fixtures by itself
def _the_viewer_server_is_installed(request):
    """What the composition root does at start-up: the TUI talks to a viewer server through a port.

    Tests run against the real adapter, which answers from ``ster.api_server``, so the tests that
    patch that module keep working. Except that it never *starts* a server for a test that is not
    about one (the rule of ``_no_background_api_server``, applied at the port): the TUI starts its
    server on a daemon thread that can outlive the test, and a thread that looks the function up
    late would find the unpatched one and bind a real port.
    """
    from ster.cli import _editor
    from ster.compose import wire
    from ster.tui import ports
    from ster.viewer_server import ApiServerViewer

    class QuietViewer(ApiServerViewer):
        def start_background(self, _taxonomy, file_path=None, **options):  # noqa: V105  # it keeps the port's signature
            return False

    about_a_server = "integration" in request.keywords or "server_own" in request.keywords
    wire(ApiServerViewer() if about_a_server else QuietViewer(), web_app=False)
    yield
    ports.install(None)
    _editor.install(None)


@pytest.fixture(autouse=True)  # noqa: V103  # pytest runs autouse fixtures by itself
def _no_web_app_unless_asked():
    """A test starts a server only on an app it asked for (``tests/support/web_app.py``).

    The wiring does not install the app for a test (``wire(web_app=False)``): a test that starts a
    server would otherwise pass only when another test had installed one first.
    """
    server_app._loader = None


@pytest.fixture(autouse=True)  # noqa: V103  # pytest runs autouse fixtures by itself
def _no_process_holds_a_port(request, monkeypatch):
    """What holds a port on the machine running the tests must not change what a test says.

    ``port_holder`` asks the operating system who listens on the configured port (8765 by default). A
    test that expects "the ster server isn't running" or the reason it was handed passed on a clean machine
    and failed on a developer's with a stray ``http.server`` there, which cost a red gate on a change that
    touched neither. Nothing holds the port unless the test says who does: those patch it themselves,
    after this, and the tests about a server are left alone.
    """
    if "integration" in request.keywords or "server_own" in request.keywords:
        return

    from ster import viz_vowl
    from ster.viz_vowl import _server

    def nobody(host=None, port=None):  # noqa: V105  # it keeps the real function's signature
        return None

    monkeypatch.setattr(_server, "port_holder", nobody)
    monkeypatch.setattr(viz_vowl, "port_holder", nobody)
