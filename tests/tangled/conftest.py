"""Shared fixtures for all test modules."""

from __future__ import annotations

import sys

import pytest

from ster import knowledge, live_vocabulary, server_app
from ster.live_source import attach_live_endpoint
from ster.model import Taxonomy
from ster.sparql_endpoint import EndpointSource
from tests.support.endpoint import serve  # noqa: F401  # fixture, see taxonomies
from tests.support.fake_endpoint import FakeEndpoint, paged_reply
from tests.support.live_state import (  # noqa: F401  # autouse fixture, see live_state
    fresh_live_state,
)
from tests.support.taxonomies import (  # noqa: F401  # fixtures, visible to every test below this folder
    BASE,
    MINIMAL_TURTLE,
    minimal_turtle,
    simple_taxonomy,
    taxonomy,
    tmp_ttl,
)


@pytest.fixture(autouse=True)  # noqa: V103  # pytest runs autouse fixtures by itself
def _plain_help_output(monkeypatch):
    """Keep typer's `--help` text free of ANSI escapes on CI as well as locally.

    typer forces Rich into terminal mode when `GITHUB_ACTIONS` (or
    `FORCE_COLOR` / `PY_COLORS`) is set, read once at import into
    `FORCE_TERMINAL`. On GitHub every help assertion then searched text laced
    with escape codes and failed, while passing locally. Patched per test
    because the value is read when help is rendered, not when typer is imported.
    See tests/tangled/unit/test_help_output_is_plain.py.
    """
    monkeypatch.setattr("typer.rich_utils.FORCE_TERMINAL", False)


@pytest.fixture(autouse=True)  # noqa: V103  # pytest runs autouse fixtures by itself
def _a_terminal_is_present(monkeypatch):
    """Tests drive prompts by patching Rich, as if someone were typing.

    Under pytest stdin is never a terminal, so ster.ask would refuse every
    question. Tests of the no-terminal path switch this back off themselves.
    """
    monkeypatch.setattr("ster.ask.has_terminal", lambda: True)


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
def _the_update_check_is_off(request, monkeypatch):
    """Keep the run from spawning background threads that ask PyPI.

    ``tests/__init__.py`` sets ``STER_NO_UPDATE_CHECK`` for the whole run, which avoids
    non-deterministic cache updates and network noise. The tests of the check itself turn it back on.
    """
    if "update_check" in request.keywords:
        monkeypatch.delenv("STER_NO_UPDATE_CHECK")


@pytest.fixture  # noqa: V103  # pytest finds it by name
def settle():
    """Wait for a Textual condition on a wall clock, not a turn count.

    ``pilot.pause()`` yields one event-loop turn, so a fixed number of pauses
    bounds the wait in *turns* while the work being waited on — a lint scan, a
    worker thread, a timer — takes *time*. Under ``-n auto`` the workers compete
    for CPU and a turn-bounded wait can expire before the work lands, which made
    the scan-on-open tests fail intermittently in CI while passing in isolation.

    A deadline holds regardless of how loaded the machine is; a passing test
    still returns as soon as the predicate is true, so this costs nothing when
    things are fast.
    The deadline scales under coverage. ``scripts/ci.sh`` runs the suite with
    ``--cov``, and instrumentation costs roughly a factor of three on every
    bytecode — so a real SHACL pass that settles in seconds uncovered can miss a
    fixed 15s deadline while ``-n auto`` workers compete for the same cores.
    That is exactly how this bit: on one commit the uninstrumented suite passed
    4,684 tests clean while the gate failed twice on the same commit, a
    different scan-on-open test each time, both because the scan had not landed
    yet — ``assert 0 == 1`` on the worklist, then no ``.problem-fix`` button to
    press.
    """
    import asyncio
    import time

    # pytest-cov imports coverage into each worker before collection, so its
    # presence is the signal — nothing to keep in sync with the CI script.
    scale = 3.0 if "coverage" in sys.modules else 1.0

    async def _settle(pilot, predicate, *, timeout: float = 15.0) -> bool:
        deadline = time.monotonic() + timeout * scale
        while time.monotonic() < deadline:
            if predicate():
                return True
            await pilot.pause()
            await asyncio.sleep(0.01)
        return predicate()

    return _settle


@pytest.fixture  # noqa: V103  # pytest finds it by name
def ontology_repo(tmp_path):
    """A throw-away git repository with a tracked ontology file (semanticdiff)."""
    from tests.support.ontology_repo import RepoBuilder

    return RepoBuilder(tmp_path / "repo")


# Mutation campaigns re-run the same tests once per mutant, and every run_sparql there started a fresh
# sandbox process (~0.3 s). The sandbox is a deadline guard around the same oxigraph query, and
# run_query_on_taxonomy already answers in-process when it cannot start one, so the mutation-marked tests
# take that path. The sandbox itself keeps its real process in the modules marked real_sandbox and in the
# unmarked tests.
def skips_the_sandbox(has_mutation_marker: bool, about_the_sandbox: bool) -> bool:
    """Whether a test answers its queries in-process: it is mutation-marked and not about the sandbox."""
    return has_mutation_marker and not about_the_sandbox


@pytest.fixture(autouse=True)  # noqa: V103  # pytest runs autouse fixtures by itself
def _mutation_tests_run_the_query_in_process(request, monkeypatch):
    marked = request.node.get_closest_marker("mutation") is not None
    if not skips_the_sandbox(marked, "real_sandbox" in request.keywords):
        return
    from ster.sparql_query import _sandbox

    def no_sandbox(_store, text, timeout):
        raise OSError("the sandbox is not started for mutation-marked tests")

    monkeypatch.setattr(_sandbox, "run_with_timeout", no_sandbox)


@pytest.fixture(autouse=True)  # noqa: V103  # pytest runs autouse fixtures by itself
def _the_viewer_server_is_installed(request):
    """What the CLI does at start-up: the TUI talks to a viewer server through a port.

    Tests run against the real adapter, which answers from ``ster.api_server``, so the tests that
    patch that module keep working. Except that it never *starts* a server for a test that is not
    about one (the rule of ``_no_background_api_server``, applied at the port): the TUI starts its
    server on a daemon thread that can outlive the test, and a thread that looks the function up
    late would find the unpatched one and bind a real port.
    """
    from ster.store.repository import FileRepository
    from ster.tui import repository
    from ster.tui import view_catalog as views
    from ster.tui import viewer_server as front_end
    from ster.view_catalog import ApiViews
    from ster.viewer_server import ApiServerViewer

    class QuietViewer(ApiServerViewer):
        def start_background(self, _taxonomy, file_path=None, **options):  # noqa: V105  # it keeps the port's signature
            return False

    about_a_server = "integration" in request.keywords or "server_own" in request.keywords
    viewer = ApiServerViewer() if about_a_server else QuietViewer()
    front_end.install(viewer)
    views.install(ApiViews(viewer))
    repository.install(FileRepository())
    yield
    repository.install(None)
    front_end.install(None)
    views.install(None)


@pytest.fixture
def live_endpoint():
    """Starts an endpoint answering *reply* and a session live on it: ``start(reply) -> (server, taxonomy)``.

    What was read from an endpoint is forgotten before and after, and every server is closed.
    """
    servers: list[FakeEndpoint] = []
    live_vocabulary.forget_all()

    def start(reply):
        servers.append(FakeEndpoint(reply, threaded=True))
        live = Taxonomy()
        attach_live_endpoint(live, EndpointSource(servers[-1].url))
        return servers[-1], live

    yield start
    live_vocabulary.forget_all()
    for server in servers:
        server.close()


@pytest.fixture
def servers():
    """Starts endpoints on free local ports: ``start(reply) -> FakeEndpoint``; every one is closed afterwards.

    The default reply is one row of a SELECT, so a test that only needs an endpoint that answers asks for none.
    """
    started: list[FakeEndpoint] = []

    def start(reply=paged_reply(["s"], [["https://example.org/zoo#A"]])) -> FakeEndpoint:
        started.append(FakeEndpoint(reply, threaded=True))
        return started[-1]

    yield start
    for server in started:
        server.close()


@pytest.fixture  # noqa: V103  # pytest finds it by name
def live_knowledge(live_endpoint):
    """``start(reply) -> (server, knowledge)``: the same, asked through the knowledge interface."""

    def start(reply):
        server, live = live_endpoint(reply)
        return server, knowledge.knowledge_of(live)

    return start


@pytest.fixture(autouse=True)  # noqa: V103  # pytest runs autouse fixtures by itself
def _no_web_app_unless_asked():
    """A test starts a server only on an app it asked for (``tests/support/web_app.py``).

    The composition root installs the app when ``ster.cli`` is imported, and that import is shared by
    every test in a process: without this reset a test that starts a server would pass only when
    another test had imported the CLI first.
    """
    server_app._loader = None
