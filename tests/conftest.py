"""Shared fixtures for all test modules."""

from __future__ import annotations

from pathlib import Path

import pytest

from ster import server_settings, store
from ster.model import Concept, ConceptScheme, Definition, Label, Taxonomy
from tests._fake_endpoint import FakeEndpoint

BASE = "https://example.org/test/"


@pytest.fixture(autouse=True)
def _plain_help_output(monkeypatch):
    """Keep typer's `--help` text free of ANSI escapes on CI as well as locally.

    typer forces Rich into terminal mode when `GITHUB_ACTIONS` (or
    `FORCE_COLOR` / `PY_COLORS`) is set, read once at import into
    `FORCE_TERMINAL`. On GitHub every help assertion then searched text laced
    with escape codes and failed, while passing locally. Patched per test
    because the value is read when help is rendered, not when typer is imported.
    See tests/unit/test_help_output_is_plain.py.
    """
    monkeypatch.setattr("typer.rich_utils.FORCE_TERMINAL", False)


@pytest.fixture(autouse=True)
def _a_terminal_is_present(monkeypatch):
    """Tests drive prompts by patching Rich, as if someone were typing.

    Under pytest stdin is never a terminal, so ster.ask would refuse every
    question. Tests of the no-terminal path switch this back off themselves.
    """
    monkeypatch.setattr("ster.ask.has_terminal", lambda: True)


@pytest.fixture(autouse=True)
def _isolate_analysis_cache(tmp_path_factory, monkeypatch):
    """Redirect the on-disk analysis cache to a per-test tmp dir and disable binary cache.

    Without this, tests read/write the developer's real
    ~/.cache/ster/analysis_cache.json: every viewer-save test re-serialised the
    real home cache, causing both disk I/O noise and potential cross-pollination.
    Isolating it keeps the suite fast and side-effect-free.
    See tests/unit/test_analysis_cache_isolation.py.
    """
    monkeypatch.setenv("STER_NO_CACHE", "1")
    cache = tmp_path_factory.mktemp("ster-analysis-cache") / "analysis_cache.json"
    monkeypatch.setattr("ster.analysis_cache._cache_path", lambda: cache)
    # Also isolate the binary cache directory
    bin_cache_dir = tmp_path_factory.mktemp("ster-bin-cache")
    monkeypatch.setattr("ster.store._cache._bin_cache_dir", lambda: bin_cache_dir)
    # ...and the remembered warm-up durations, which a warm-up of any file with a path writes
    monkeypatch.setattr("ster.warmup._DURATIONS_FILE", bin_cache_dir / "warmup_durations.json")


# Modules that test server startup itself, and so must reach the real function.
_SERVER_OWN_TESTS = frozenset(
    {
        "tests.unit.test_server_startup",
        "tests.unit.test_api_server_background",
        "tests.unit.test_own_port",
        "tests.unit.test_tui_context_server",
        "tests.step_defs.test_server_startup",
    }
)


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
    if "integration" in request.keywords or request.module.__name__ in _SERVER_OWN_TESTS:
        return

    from ster import api_server

    monkeypatch.setattr(api_server, "start_background", lambda *args, **kwargs: False)


@pytest.fixture(autouse=True)
def _disable_version_check(request, monkeypatch):
    """Prevent tests from spawning background threads to check PyPI.

    This avoids non-deterministic cache updates and network noise.
    We skip this for the tests that specifically test the version check logic.
    """
    if request.module.__name__ in ("tests.test_cli", "tests.test_version"):
        return

    from ster import _version as version_module
    from ster import cli

    # Mock the high-level functions that trigger the check
    monkeypatch.setattr(cli._app, "_check_new_version", lambda: None)
    monkeypatch.setattr(version_module, "check_update", lambda: None)


@pytest.fixture(autouse=True)
def _forbid_real_config_writes(monkeypatch):
    """Fail loudly if a test reaches the developer's real ~/.config/ster.

    ``_isolate_prefs_globally`` below redirects every path we know about, but
    that is a list someone has to remember to extend. A module that adds a new
    config file, or an autouse fixture that writes one before the redirect is
    in place, silently starts using the real thing — and then the suite passes
    or fails depending on whose machine it runs on, which is the worst kind of
    test failure to chase because it does not reproduce.

    Reads are left alone: a missing real file is the same as a default, and
    some code legitimately probes for one. Writes are the problem, so writes
    are what this catches.
    """
    import builtins

    real_open = builtins.open
    real_home = Path.home() / ".config" / "ster"

    def guarded_open(file, mode="r", *args, **kwargs):
        if any(flag in str(mode) for flag in ("w", "a", "x", "+")):
            try:
                target = Path(file).resolve()
            except (TypeError, ValueError, OSError):
                target = None
            if target is not None and real_home.resolve() in target.parents:
                raise AssertionError(
                    f"test wrote to the real user config: {target}\n"
                    "Redirect it in _isolate_prefs_globally (tests/conftest.py) "
                    "rather than letting the suite depend on this machine."
                )
        return real_open(file, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", guarded_open)

    original_write_text = Path.write_text

    def guarded_write_text(self, *args, **kwargs):
        if real_home.resolve() in self.resolve().parents:
            raise AssertionError(f"test wrote to the real user config: {self}")
        return original_write_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", guarded_write_text)


@pytest.fixture(autouse=True)
def _isolate_prefs_globally(tmp_path_factory, monkeypatch):
    """Redirect every on-disk preference file to a per-test tmp dir.

    Without this, tests read (and *write*) the developer's real
    ~/.config/ster/*.json — theme, configured languages, the metadata-property
    catalogs, the plugin config. That both pollutes real config and makes tests
    order-dependent: e.g. the annotation picker's options come from
    ``load_metadata_props()``, so a leaked catalog changes what predicates are
    offered. Isolating the prefs makes every test see the clean defaults.

    The name is deliberately *not* ``_isolate_prefs``: several modules define a
    local autouse fixture by that name, which would shadow this one and silently
    re-expose whatever paths the local version forgets to patch. Keeping the
    names distinct makes both run, so the full set is always covered.
    """
    from ster.git.manager import _config_store as git_config_store
    from ster.nav import prefs
    from ster.plugins.semanticlint import config as sl_config

    d = tmp_path_factory.mktemp("ster-prefs")
    for attr in (
        "_prefs_path",
        "_lang_prefs_path",
        "_configured_langs_path",
        "_metadata_props_path",
        "_entity_metadata_props_path",
    ):
        monkeypatch.setattr(prefs, attr, lambda a=attr: d / f"{a}.json")
    monkeypatch.setattr(sl_config, "_config_path", lambda: d / "quality.json")
    # Module-level constants rather than functions, so they are patched by value.
    # Both were found by _forbid_real_config_writes above, which is what it is
    # for: this list is one somebody has to remember to extend, and nobody did.
    monkeypatch.setattr(server_settings, "_SERVER_CONFIG_FILE", d / "server_config.json")
    monkeypatch.setattr(server_settings, "_TOKEN_FILE", d / "api_token")
    monkeypatch.setattr(git_config_store, "CONFIG_FILE", d / "git_repos.json")
    monkeypatch.setattr(git_config_store, "CONFIG_DIR", d)
    from ster import sparql_endpoint

    monkeypatch.setattr(sparql_endpoint, "_CONFIG_FILE", d / "endpoint.json")
    from ster import endpoint_cache, endpoint_credentials, graph_origin

    monkeypatch.setattr(endpoint_credentials, "_FILE", d / "endpoint_credentials.json")

    monkeypatch.setattr(endpoint_cache, "CACHE_DIR", d / "endpoints")
    # Process-wide state: no test may inherit another's endpoint (undone by monkeypatch after each test).
    monkeypatch.setattr(graph_origin, "_current", None)
    from ster.cli import _home

    monkeypatch.setattr(_home, "_RETIRED_CACHE", d / "retired-ontologies-cache")


MINIMAL_TURTLE = """\
@prefix skos:    <http://www.w3.org/2004/02/skos/core#> .
@prefix dcterms: <http://purl.org/dc/terms/> .
@prefix t:       <https://example.org/test/> .

t:Scheme a skos:ConceptScheme ;
    dcterms:title "Test Taxonomy"@en , "Taxonomie de Test"@fr ;
    skos:hasTopConcept t:Top .

t:Top a skos:Concept ;
    skos:inScheme t:Scheme ;
    skos:topConceptOf t:Scheme ;
    skos:prefLabel "Top Concept"@en , "Concept Principal"@fr ;
    skos:definition "The root concept."@en ;
    skos:narrower t:Child1 , t:Child2 .

t:Child1 a skos:Concept ;
    skos:inScheme t:Scheme ;
    skos:prefLabel "Child One"@en , "Enfant Un"@fr ;
    skos:broader t:Top ;
    skos:narrower t:Grandchild .

t:Child2 a skos:Concept ;
    skos:inScheme t:Scheme ;
    skos:prefLabel "Child Two"@en , "Enfant Deux"@fr ;
    skos:altLabel "Second child"@en ;
    skos:broader t:Top .

t:Grandchild a skos:Concept ;
    skos:inScheme t:Scheme ;
    skos:prefLabel "Grandchild"@en ;
    skos:broader t:Child1 .
"""


@pytest.fixture
def minimal_turtle() -> str:
    return MINIMAL_TURTLE


@pytest.fixture
def tmp_ttl(tmp_path: Path, minimal_turtle: str) -> Path:
    """Write minimal turtle to a temp file and return the path."""
    p = tmp_path / "test.ttl"
    p.write_text(minimal_turtle, encoding="utf-8")
    return p


@pytest.fixture
def taxonomy(tmp_ttl: Path) -> Taxonomy:
    """Load the minimal taxonomy from disk."""
    return store.load(tmp_ttl)


@pytest.fixture
def simple_taxonomy() -> Taxonomy:
    """Build a minimal Taxonomy in memory (no disk I/O)."""
    t = Taxonomy()
    scheme = ConceptScheme(
        uri=BASE + "Scheme",
        labels=[Label(lang="en", value="Test Taxonomy")],
        top_concepts=[BASE + "Top"],
        base_uri=BASE,
    )
    top = Concept(
        uri=BASE + "Top",
        labels=[
            Label(lang="en", value="Top Concept"),
            Label(lang="fr", value="Concept Principal"),
        ],
        definitions=[Definition(lang="en", value="The root.")],
        narrower=[BASE + "Child1", BASE + "Child2"],
        top_concept_of=BASE + "Scheme",
    )
    child1 = Concept(
        uri=BASE + "Child1",
        labels=[Label(lang="en", value="Child One")],
        broader=[BASE + "Top"],
        narrower=[BASE + "Grandchild"],
    )
    child2 = Concept(
        uri=BASE + "Child2",
        labels=[Label(lang="en", value="Child Two")],
        broader=[BASE + "Top"],
    )
    grandchild = Concept(
        uri=BASE + "Grandchild",
        labels=[Label(lang="en", value="Grandchild")],
        broader=[BASE + "Child1"],
    )
    t.schemes[scheme.uri] = scheme
    for c in (top, child1, child2, grandchild):
        t.concepts[c.uri] = c
    from ster.handles import assign_handles

    assign_handles(t)
    return t


@pytest.fixture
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
    import sys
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


@pytest.fixture
def ontology_repo(tmp_path):
    """A throw-away git repository with a tracked ontology file (semanticdiff)."""
    from tests._ontology_repo import RepoBuilder

    return RepoBuilder(tmp_path / "repo")


@pytest.fixture
def serve():
    """A throwaway SPARQL endpoint per call, closed at the end of the test: ``serve(reply=None)``."""
    servers: list[FakeEndpoint] = []

    def start(reply=None) -> FakeEndpoint:
        server = FakeEndpoint(reply) if reply else FakeEndpoint()
        servers.append(server)
        return server

    yield start
    for server in servers:
        server.close()


# Mutation campaigns re-run the same tests once per mutant, and every run_sparql there started a fresh
# sandbox process (~0.3 s). The sandbox is a deadline guard around the same oxigraph query, and
# run_query_on_taxonomy already answers in-process when it cannot start one, so the mutation-marked tests
# take that path. The sandbox itself keeps its real process in test_sparql_run.py and the unmarked tests.
REAL_SANDBOX_MODULES = frozenset({"test_sparql_run"})


def skips_the_sandbox(has_mutation_marker: bool, module_name: str) -> bool:
    """Whether a test answers its queries in-process: it is mutation-marked and not about the sandbox."""
    return has_mutation_marker and module_name.rsplit(".", 1)[-1] not in REAL_SANDBOX_MODULES


@pytest.fixture(autouse=True)  # noqa: V103  # pytest runs autouse fixtures by itself
def _mutation_tests_run_the_query_in_process(request, monkeypatch):
    marked = request.node.get_closest_marker("mutation") is not None
    if not skips_the_sandbox(marked, request.module.__name__):
        return
    from ster.sparql_query import _sandbox

    def no_sandbox(store, text, timeout):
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
    from ster.tui import viewer_server as front_end
    from ster.viewer_server import ApiServerViewer

    class QuietViewer(ApiServerViewer):
        def start_background(self, taxonomy, file_path=None, **options):
            return False

    about_a_server = "integration" in request.keywords or (
        request.module.__name__ in _SERVER_OWN_TESTS
    )
    front_end.install(ApiServerViewer() if about_a_server else QuietViewer())
    yield
    front_end.install(None)
