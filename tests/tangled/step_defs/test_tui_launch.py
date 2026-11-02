"""BDD step defs for the TUI entry points (tests/features/tui/launch.feature).

The app class and the runner are stand-ins: the scenarios are about what the entry
points hand to the app, not about starting a terminal.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from pytest_bdd import given, parsers, scenarios, then, when  # noqa: F401

from ster.model import Taxonomy
from ster.sparql_endpoint import EndpointSource
from ster.tui import _launch

scenarios("../../features/tui/launch.feature")


@pytest.fixture  # noqa: V103  # pytest hands it to the tests that name it
def ctx():
    return {}


@pytest.fixture  # noqa: V103  # pytest hands it to the tests that name it
def stand_ins(ctx):
    """OntologyApp and run_app replaced for the length of one scenario."""
    app = MagicMock()
    app.tax = Taxonomy()
    app._loaded_successfully = True
    app_class = MagicMock(return_value=app)
    runner = MagicMock()
    with patch("ster.tui.app.OntologyApp", app_class), patch("ster.tui._run.run_app", runner):
        ctx.update(app=app, app_class=app_class, runner=runner)
        yield ctx


@when(parsers.parse('the browser is launched on the file "{name}" in French'))  # noqa: V103  # pytest-bdd reads it
def launch_on_file(stand_ins, name):
    stand_ins["returned"] = _launch.launch_file(Path(name), lang="fr")


@when("the browser is launched on a file the app could not load")  # noqa: V103  # pytest-bdd reads it
def launch_on_failing_file(stand_ins):
    stand_ins["app"]._loaded_successfully = False
    stand_ins["returned"] = _launch.launch_file(Path("broken.ttl"))


@when("the browser is launched on an ontology in memory")  # noqa: V103  # pytest-bdd reads it
def launch_on_memory(stand_ins):
    stand_ins["taxonomy"] = Taxonomy()
    _launch.launch(stand_ins["taxonomy"], source="memory")


@when(parsers.parse('the browser is launched on the endpoint "{url}"'))  # noqa: V103  # pytest-bdd reads it
def launch_on_endpoint(stand_ins, url):
    _launch.launch_endpoint(EndpointSource(url=url))


@then(parsers.parse('the app is built to load "{name}" progressively in "{lang}"'))  # noqa: V103  # pytest-bdd reads it
def app_loads_file(ctx, name, lang):
    _args, kwargs = ctx["app_class"].call_args
    assert (kwargs["path"], kwargs["source"], kwargs["lang"]) == (Path(name), name, lang)
    assert kwargs["progressive_startup"] is True


@then("the app is run")  # noqa: V103  # pytest-bdd reads it
def app_is_run(ctx):
    ctx["runner"].assert_called_once_with(ctx["app"])


@then("the launch returns the ontology the app loaded")  # noqa: V103  # pytest-bdd reads it
def returns_loaded(ctx):
    assert ctx["returned"] is ctx["app"].tax


@then("the launch returns no ontology")  # noqa: V103  # pytest-bdd reads it
def returns_none(ctx):
    assert ctx["returned"] is None


@then("the app is built on that ontology with no file to save to")  # noqa: V103  # pytest-bdd reads it
def app_on_memory(ctx):
    args, kwargs = ctx["app_class"].call_args
    assert args == (ctx["taxonomy"],)
    assert (kwargs["source"], kwargs["path"]) == ("memory", None)


@then(parsers.parse('the app is built with the source "{url}" and a loader'))  # noqa: V103  # pytest-bdd reads it
def app_on_endpoint(ctx, url):
    args, kwargs = ctx["app_class"].call_args
    assert args == (None,)
    assert kwargs["source"] == url
    assert kwargs["progressive_startup"] is True
    assert callable(kwargs["loader"])
