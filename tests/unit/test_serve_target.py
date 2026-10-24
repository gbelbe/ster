"""What ``ster serve`` serves: a file or a live endpoint, chosen once, started the same way."""

from __future__ import annotations

from pathlib import Path

import pytest

from ster.graph_source import live_endpoint_of
from ster.serve_target import EndpointTarget, FileTarget
from ster.sparql_endpoint import EndpointSource
from tests.support.serve_harness import serve_cli
from tests.unit.test_live_session import _endpoint_answering

TTL = """@prefix owl: <http://www.w3.org/2002/07/owl#> .
<https://example.org/A> a owl:Class .
"""


@pytest.fixture
def endpoint():
    server = _endpoint_answering()
    yield server
    server.close()


@pytest.fixture
def ontology(tmp_path: Path) -> Path:
    path = tmp_path / "o.ttl"
    path.write_text(TTL)
    return path


def test_file_target_loads_watches_and_saves(ontology):
    target = FileTarget(ontology)
    taxonomy = target.load()

    target.save(taxonomy)

    assert target.file_path == ontology
    assert target.base_dir == ontology.parent
    assert target.renderer() is not None
    assert "https://example.org/A" in taxonomy.owl_classes


def test_endpoint_target_attaches_the_endpoint_without_reading_it_and_never_saves(endpoint):
    target = EndpointTarget(EndpointSource(endpoint.url, live=True))

    taxonomy = target.load()
    target.save(taxonomy)

    assert live_endpoint_of(taxonomy) is not None
    # only the connection is checked: nothing about the graph is read before an agent asks for it
    assert [r["query"] for r in endpoint.requests] == ["ASK { ?s ?p ?o }"]


def test_endpoint_target_has_no_file_path_and_no_watcher(endpoint):
    target = EndpointTarget(EndpointSource(endpoint.url, live=True))

    assert target.file_path is None
    assert target.context == []
    assert target.renderer() is None
    assert target.watch(object(), object()) is None  # type: ignore[arg-type]
    assert target.label.endswith("(live)")


def test_target_chosen_from_file_or_endpoint_not_both(monkeypatch, tmp_path, ontology, endpoint):
    served = serve_cli(monkeypatch, tmp_path, [str(ontology), "--endpoint", endpoint.url])

    assert served.exit_code != 0
    assert "not both" in served.banner
    assert not served.started


def test_neither_file_nor_endpoint_is_a_usage_error(monkeypatch, tmp_path):
    served = serve_cli(monkeypatch, tmp_path, [])

    assert served.exit_code != 0
    assert "--endpoint" in served.banner
    assert not served.started


def test_context_files_with_an_endpoint_is_a_usage_error(monkeypatch, tmp_path, ontology, endpoint):
    served = serve_cli(monkeypatch, tmp_path, ["--endpoint", endpoint.url, "-x", str(ontology)])

    assert served.exit_code != 0
    assert "needs a FILE" in served.banner
    assert not served.started
