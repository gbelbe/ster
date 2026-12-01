"""Every fixture a test that is not light may ask for: what the tangled tests' conftest used to give them all.

The bricks that hold the editor's heavy tests (the TUI, the CLI, the web app, MCP, the editor core) star-import
this module in their conftest, so a test sees what it saw when it lived with the tangled tests. A brick that wants
less imports the support modules it needs by name instead.
"""

from __future__ import annotations

from tests.support.endpoint import serve
from tests.support.live_endpoints import live_endpoint, live_knowledge, servers
from tests.support.live_state import fresh_live_state
from tests.support.no_server import (
    _no_background_api_server,
    _no_process_holds_a_port,
    _no_web_app_unless_asked,
    _the_viewer_server_is_installed,
)
from tests.support.ontology_repo import ontology_repo
from tests.support.query_sandbox import _mutation_tests_run_the_query_in_process, skips_the_sandbox
from tests.support.taxonomies import (
    BASE,
    MINIMAL_TURTLE,
    minimal_turtle,
    simple_taxonomy,
    taxonomy,
    tmp_ttl,
)
from tests.support.terminal import _a_terminal_is_present, _plain_help_output
from tests.support.textual_wait import settle
from tests.support.update_check import _the_update_check_is_off

__all__ = [
    "BASE",
    "MINIMAL_TURTLE",
    "_a_terminal_is_present",
    "_mutation_tests_run_the_query_in_process",
    "_no_background_api_server",
    "_no_process_holds_a_port",
    "_no_web_app_unless_asked",
    "_plain_help_output",
    "_the_update_check_is_off",
    "_the_viewer_server_is_installed",
    "fresh_live_state",
    "live_endpoint",
    "live_knowledge",
    "minimal_turtle",
    "ontology_repo",
    "serve",
    "servers",
    "settle",
    "simple_taxonomy",
    "skips_the_sandbox",
    "taxonomy",
    "tmp_ttl",
]
