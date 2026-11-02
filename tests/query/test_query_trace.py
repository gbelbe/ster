"""Portable query-trace journal and PROV materialization tests."""

from __future__ import annotations

import json
import runpy
import sys

import pytest
from rdflib import Graph, Literal, URIRef
from rdflib.namespace import OWL, PROV, RDF

from ster.query_trace.jsonl import JsonlTraceRecorder, read_events
from ster.query_trace.materialize import KAIQ, materialize_events
from ster.query_trace.model import Event
from ster.query_trace.recorder import (
    NoOpTraceRecorder,
    configure,
    configure_from_environment,
    get_recorder,
)
from ster.query_trace.subgraph import trace_subgraph
from ster.query_trace.validation import validate_events

COMPLETED = "completed"
JSONL = "*.jsonl"
STEP_COMPLETED = "step_completed"
STATUS = "status"
STEP_1 = "step-1"
STEP_2 = "step-2"
RESOLVE_THE_ENTITY = "Resolve the entity"
SELECT_WHERE = "SELECT * WHERE {}"


def test_jsonl_recorder_writes_one_journal_with_ordered_events(tmp_path):
    recorder = JsonlTraceRecorder(tmp_path)
    ref = recorder.start_run("What is Ontology?", graph_id="kai")
    recorder.record(
        Event(
            kind=STEP_COMPLETED,
            run_id=ref.run_id,
            trace_id=ref.trace_id,
            sequence=2,
            step_id=STEP_1,
            payload={"objective": RESOLVE_THE_ENTITY, "query": SELECT_WHERE},
        )
    )
    recorder.finish(ref)

    path = next(tmp_path.rglob(JSONL))
    events = list(read_events(path))
    assert [event.kind for event in events] == [
        "run_started",
        STEP_COMPLETED,
        "run_completed",
    ]
    assert [event.sequence for event in events] == [1, 2, 3]
    assert json.loads(path.read_text().splitlines()[-1])["payload"][STATUS] == COMPLETED
    assert validate_events(events) == []


def test_trace_validation_rejects_non_contiguous_events():
    events = [
        Event("run_started", "run", "trace", 1),
        Event("run_completed", "run", "trace", 3),
    ]
    errors = validate_events(events)
    assert "event sequences must be contiguous starting at 1" in errors


def test_trace_validation_reports_all_structural_errors():
    events = [
        Event(STEP_COMPLETED, "run-a", "trace-a", 2, event_id="duplicate"),
        Event(STEP_COMPLETED, "run-b", "trace-b", 2, event_id="duplicate"),
    ]

    errors = validate_events(events)

    assert "trace contains multiple run IDs" in errors
    assert "trace contains multiple trace IDs" in errors
    assert "trace must start with run_started" in errors
    assert "trace must end with run_completed or run_failed" in errors
    assert "trace must contain exactly one run_started event" in errors
    assert "trace must contain exactly one terminal event" in errors
    assert "event IDs must be unique" in errors


def test_trace_validation_rejects_an_empty_journal():
    assert validate_events([]) == ["trace contains no events"]


def test_jsonl_reader_skips_blank_lines_and_reports_invalid_lines(tmp_path):
    path = tmp_path / "trace.jsonl"
    path.write_text("\nnot json\n", encoding="utf-8")

    with pytest.raises(ValueError, match="invalid event at line 2"):
        list(read_events(path))


def test_trace_materializes_steps_queries_and_results_as_prov_dataset(tmp_path):
    recorder = JsonlTraceRecorder(tmp_path)
    ref = recorder.start_run("What is Ontology?", graph_id="kai")
    recorder.record(
        Event(
            "step_planned",
            ref.run_id,
            ref.trace_id,
            2,
            step_id=STEP_1,
            payload={
                "objective": RESOLVE_THE_ENTITY,
                "natural_language": "Find the entity labelled Ontology.",
            },
        )
    )
    recorder.record(
        Event(
            STEP_COMPLETED,
            ref.run_id,
            ref.trace_id,
            3,
            step_id=STEP_1,
            payload={
                STATUS: COMPLETED,
                "query_id": "query-1",
                "query": SELECT_WHERE,
                "result_id": "result-1",
                "row_count": 1,
            },
        )
    )
    recorder.finish(ref)

    dataset = materialize_events(read_events(next(tmp_path.rglob(JSONL))))
    graph = dataset.graph(f"urn:kaiq:trace:{ref.run_id}")
    assert (None, None, None) in graph
    assert any(str(value) == RESOLVE_THE_ENTITY for _, _, value in graph)
    assert any(str(value) == SELECT_WHERE for _, _, value in graph)
    assert any(str(value) == "1" for _, _, value in graph)


def test_trace_materializes_each_step_state_with_its_own_status():
    events = [
        Event("run_started", "run-1", "trace-1", 1, payload={"question": "Q"}),
        Event("step_planned", "run-1", "trace-1", 2, step_id=STEP_1),
        Event("step_started", "run-1", "trace-1", 3, step_id=STEP_1),
        Event(STEP_COMPLETED, "run-1", "trace-1", 4, step_id=STEP_1, payload={STATUS: COMPLETED}),
        Event("step_failed", "run-1", "trace-1", 5, step_id=STEP_2),
        Event("run_failed", "run-1", "trace-1", 6, payload={STATUS: "failed"}),
    ]

    graph = materialize_events(events).graph(URIRef("urn:kaiq:trace:run-1"))

    step_one = next(graph.subjects(KAIQ.stepId, Literal(STEP_1)))
    assert set(graph.objects(step_one, KAIQ.status)) == {KAIQ.Planned, KAIQ.Running, KAIQ.completed}
    assert (step_one, PROV.startedAtTime, None) in graph
    assert (step_one, PROV.endedAtTime, None) in graph
    step_two = next(graph.subjects(KAIQ.stepId, Literal(STEP_2)))
    assert set(graph.objects(step_two, KAIQ.status)) == {KAIQ.failed}
    assert (step_two, PROV.startedAtTime, None) not in graph


def _materialize_completed_step(payload: dict) -> Graph:
    events = [
        Event("run_started", "run-1", "trace-1", 1, payload={"question": "Q"}),
        Event(
            STEP_COMPLETED,
            "run-1",
            "trace-1",
            2,
            step_id=STEP_1,
            payload={STATUS: COMPLETED, **payload},
        ),
        Event("run_completed", "run-1", "trace-1", 3, payload={STATUS: COMPLETED}),
    ]
    return materialize_events(events).graph(URIRef("urn:kaiq:trace:run-1"))


def test_trace_materializes_each_binding_with_its_kind_types_and_optional_label():
    graph = _materialize_completed_step(
        {
            "result_id": "result-1",
            "domain_bindings": [
                {
                    "variable": "entity",
                    "value": "https://example.org/Ontology",
                    "label": "Ontology",
                    "kind": "class",
                    "rdf_types": [str(OWL.Class)],
                },
                {"variable": "other", "value": "https://example.org/Other"},
            ],
        }
    )

    result = URIRef("urn:kaiq:result:result-1")
    first = URIRef("urn:kaiq:binding:result-1:0")
    second = URIRef("urn:kaiq:binding:result-1:1")
    ontology = URIRef("https://example.org/Ontology")
    assert (result, KAIQ.hasBinding, first) in graph
    assert (result, KAIQ.hasBinding, second) in graph
    assert (first, KAIQ.variable, Literal("entity")) in graph
    assert (first, KAIQ.referencesResource, ontology) in graph
    assert (first, KAIQ.label, Literal("Ontology")) in graph
    assert (first, KAIQ.entityKind, Literal("class")) in graph
    assert (ontology, RDF.type, OWL.Class) in graph
    assert (second, KAIQ.variable, Literal("other")) in graph
    assert set(graph.objects(second, KAIQ.label)) == set()
    assert set(graph.objects(second, KAIQ.entityKind)) == set()


def test_trace_links_a_query_without_text_and_a_result_without_row_count():
    graph = _materialize_completed_step({"query_id": "query-1", "result_id": "result-1"})

    step = next(graph.subjects(KAIQ.stepId, Literal(STEP_1)))
    query = URIRef("urn:kaiq:query:query-1")
    result = URIRef("urn:kaiq:result:result-1")
    assert (step, PROV.used, query) in graph
    assert (query, RDF.type, KAIQ.SPARQLQuery) in graph
    assert set(graph.objects(query, KAIQ.queryText)) == set()
    assert (step, PROV.generated, result) in graph
    assert (result, RDF.type, KAIQ.QueryResult) in graph
    assert set(graph.objects(result, KAIQ.rowCount)) == set()


def test_trace_configuration_can_enable_and_disable_recording(tmp_path):
    configure(True, str(tmp_path))
    assert get_recorder().enabled() is True
    configure(False)
    assert isinstance(get_recorder(), NoOpTraceRecorder)


def test_trace_configuration_reads_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("STER_QUERY_TRACE", "true")
    monkeypatch.setenv("STER_QUERY_TRACE_DIR", str(tmp_path))
    configure_from_environment()
    assert get_recorder().enabled() is True
    monkeypatch.setenv("STER_QUERY_TRACE", "off")
    configure_from_environment()
    assert isinstance(get_recorder(), NoOpTraceRecorder)


def test_trace_subgraph_connects_binding_to_bounded_domain_graph(tmp_path):
    from rdflib import Graph, URIRef

    recorder = JsonlTraceRecorder(tmp_path)
    ref = recorder.start_run("Find ontology")
    recorder.record(
        Event(
            STEP_COMPLETED,
            ref.run_id,
            ref.trace_id,
            2,
            step_id=STEP_1,
            payload={
                STATUS: COMPLETED,
                "result_id": "result-1",
                "row_count": 1,
                "domain_bindings": [
                    {
                        "variable": "entity",
                        "value": "https://example.org/Ontology",
                        "label": "Ontology",
                    }
                ],
            },
        )
    )
    recorder.finish(ref)
    dataset = materialize_events(read_events(next(tmp_path.rglob(JSONL))))
    domain = Graph()
    ontology = URIRef("https://example.org/Ontology")
    related = URIRef("https://example.org/Related")
    predicate = URIRef("https://example.org/relatedTo")
    domain.add((ontology, predicate, related))
    output = trace_subgraph(dataset, ref.run_id, domain, domain_hops=1)
    assert (ontology, predicate, related) in output


def test_trace_cli_inspects_a_recorded_trace(tmp_path, monkeypatch, capsys):
    recorder = JsonlTraceRecorder(tmp_path)
    ref = recorder.start_run("Inspect this trace")
    recorder.finish(ref)
    path = next(tmp_path.rglob(JSONL))
    monkeypatch.setattr(sys, "argv", ["ster-trace", "inspect", str(path)])

    runpy.run_module("ster.query_trace.cli", run_name="__main__")

    output = capsys.readouterr().out
    assert f"Run: {ref.run_id}" in output
    assert "Question: Inspect this trace" in output


def test_trace_cli_validates_a_recorded_trace(tmp_path, monkeypatch, capsys):
    recorder = JsonlTraceRecorder(tmp_path)
    ref = recorder.start_run("Validate this trace")
    recorder.finish(ref)
    path = next(tmp_path.rglob(JSONL))
    monkeypatch.setattr(sys, "argv", ["ster-trace", "validate", str(path)])

    runpy.run_module("ster.query_trace.cli", run_name="__main__")

    assert "valid trace: 2 events" in capsys.readouterr().out
