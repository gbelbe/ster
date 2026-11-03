"""Step definitions for features/cli/endpoint_cache.feature."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from typer.testing import CliRunner

from ster import endpoint_cache as cache
from ster import graph_origin
from ster import sparql_endpoint as ep
from ster.cli import _endpoint_plan as plan
from ster.cli import app
from tests.support.fake_endpoint import FakeEndpoint

scenarios("../../features/cli/endpoint_cache.feature")

_runner = CliRunner()
TWO_DAYS = timedelta(days=2)


@pytest.fixture
def ctx(tmp_path, monkeypatch) -> dict[str, Any]:
    monkeypatch.setattr(ep, "_CONFIG_FILE", tmp_path / "endpoint.json")
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path / "endpoints")
    state: dict[str, Any] = {}
    yield state
    graph_origin.set_origin(None)
    state["server"].close()


@given("a SPARQL endpoint that holds two concepts")  # noqa: V103
def endpoint_with_two_concepts(ctx):
    ctx["server"] = FakeEndpoint()


@given("the endpoint was loaded and saved")  # noqa: V103
def loaded_and_saved(ctx):
    ep.load(ep.EndpointSource(ctx["server"].url))


@given("the saved copy is two days old")  # noqa: V103
def two_days_old(ctx):
    copy = cache.lookup(ctx["server"].url, None, None)
    old = datetime.now(UTC) - TWO_DAYS
    fetched = cache.Fetched(copy.endpoint, None, None, copy.triples, False, copy.limit, old)
    cache.store(fetched, cache.read(copy))


@when("I print the endpoint's tree")  # noqa: V103
def print_tree(ctx):
    result = _runner.invoke(app, ["show", "--endpoint", ctx["server"].url, "--plain"])
    assert result.exit_code == 0, result.output
    ctx["output"] = result.output


@when("I load the saved copy")  # noqa: V103
def load_saved(ctx):
    ctx["asked"] = len(ctx["server"].requests)
    source = ep.EndpointSource(ctx["server"].url)
    ctx["snapshot"] = ep.load(replace(source, saved=ep.saved_copy(source)))


@then("a saved copy of the endpoint exists")  # noqa: V103
def copy_exists(ctx):
    assert cache.lookup(ctx["server"].url, None, None) is not None


@then("the endpoint was not asked again")  # noqa: V103
def not_asked(ctx):
    assert len(ctx["server"].requests) == ctx["asked"]


@then(parsers.parse('the tree shows the concept "{name}"'))  # noqa: V103
def tree_shows(ctx, name):
    assert f"https://example.org/e#{name}" in ctx["snapshot"].taxonomy.concepts


@then("the saved copy is newer than two days")  # noqa: V103
def copy_is_fresh(ctx):
    copy = cache.lookup(ctx["server"].url, None, None)
    assert datetime.now(UTC) - copy.fetched_at < TWO_DAYS


@then(parsers.parse('there is no saved copy of the named graph "{graph}"'))  # noqa: V103
def no_graph_copy(ctx, graph):
    assert cache.lookup(ctx["server"].url, graph, None) is None


# ── the menu, the limit, the retention and the viewer's start ─────────────────


def _copy_of(ctx, limit=None):
    return cache.lookup(ctx["server"].url, None, None)


@when(parsers.parse("I am offered the saved copy while the endpoint holds {more:d} more triples"))  # noqa: V103
def offered_with_growth(ctx, more, capsys):
    copy = _copy_of(ctx)
    plan.choose_saved(copy, copy.triples + more, lambda *_a, **k: k["default"])
    ctx["menu"] = capsys.readouterr().out


@when("I am offered the saved copy while the endpoint's size is unknown")  # noqa: V103
def offered_unknown_size(ctx, capsys):
    plan.choose_saved(_copy_of(ctx), None, lambda *_a, **k: k["default"])
    ctx["menu"] = capsys.readouterr().out


@when(parsers.parse('I am offered the saved copy and answer "{answer}"'))  # noqa: V103
def offered_and_answered(ctx, answer):
    copy = _copy_of(ctx)
    ctx["loaded"] = plan.choose_saved(copy, copy.triples, lambda *_a, **_k: answer)


@when("I am offered the saved copy and just press Enter")  # noqa: V103
def offered_and_enter(ctx):
    copy = _copy_of(ctx)
    ctx["loaded"] = plan.choose_saved(copy, copy.triples, lambda *_a, **k: k["default"])


@given(parsers.parse("the endpoint was loaded with a row limit of {limit:d}"))  # noqa: V103
def loaded_with_limit(ctx, limit):
    ep.load(ep.EndpointSource(ctx["server"].url, limit=limit))


@when("I load six different graphs of the endpoint")  # noqa: V103
def load_six_graphs(ctx):
    ctx["graphs"] = [f"https://example.org/graphs/g{n}" for n in range(6)]
    for graph in ctx["graphs"]:
        ep.load(ep.EndpointSource(ctx["server"].url, graph=graph))


@when("I start the viewer from the saved copy")  # noqa: V103
def start_from_saved(ctx):
    source = ep.EndpointSource(ctx["server"].url)
    ctx["notice"] = _start(ctx, replace(source, saved=ep.saved_copy(source)))


@when("I start the viewer from the endpoint")  # noqa: V103
def start_from_endpoint(ctx):
    ctx["notice"] = _start(ctx, ep.EndpointSource(ctx["server"].url))


@when(parsers.parse("I start the viewer from the endpoint with a row limit of {limit:d}"))  # noqa: V103
def start_with_limit(ctx, limit):
    ctx["notice"] = _start(ctx, ep.EndpointSource(ctx["server"].url, limit=limit))


def _start(ctx, source):
    _taxonomy, notice = ep.loader_for(source)(None)
    return notice


@then(parsers.parse('the menu says "{text}"'))  # noqa: V103
def menu_says(ctx, text):
    assert text in ctx["menu"]


@then("the saved copy is loaded")  # noqa: V103
def copy_loaded(ctx):
    assert ctx["loaded"] is True


@then("the saved copy is refetched")  # noqa: V103
def copy_refetched(ctx):
    assert ctx["loaded"] is False


@then(parsers.parse("the saved copy serves a read with a row limit of {limit:d}"))  # noqa: V103
def serves_limit(ctx, limit):
    source = ep.EndpointSource(ctx["server"].url, limit=limit)
    assert ep.saved_copy(source) is not None


@then("the saved copy does not serve a read with the default row limit")  # noqa: V103
def does_not_serve_default(ctx):
    assert ep.saved_copy(ep.EndpointSource(ctx["server"].url)) is None


@then(parsers.parse("{count:d} saved copies exist"))  # noqa: V103
def copies_exist(ctx, count):
    assert len([d for d in cache.CACHE_DIR.iterdir() if d.is_dir()]) == count


@then("the first graph's copy is gone")  # noqa: V103
def first_gone(ctx):
    assert cache.lookup(ctx["server"].url, ctx["graphs"][0], None) is None


@then(parsers.parse('the notice says "{text}"'))  # noqa: V103
def notice_says(ctx, text):
    assert text in (ctx["notice"] or "")


@then("there is no notice")  # noqa: V103
def no_notice(ctx):
    assert ctx["notice"] is None


@then(parsers.parse('the session records that the graph came from the "{where}"'))  # noqa: V103
def origin_recorded(ctx, where):
    assert graph_origin.current().loaded_from == where
