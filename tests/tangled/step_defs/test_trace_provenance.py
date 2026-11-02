"""BDD step definitions for tests/features/mcp/trace_provenance.feature."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from rdflib import Dataset, Literal, URIRef

from ster import mcp_context
from ster.query_trace import recorder as trace_recorder
from ster.query_trace.materialize import KAIQ, PROV
from ster.query_trace.model import Event
from ster.query_trace.recorder import NoOpTraceRecorder, configure

scenarios("../../features/mcp/trace_provenance.feature")

EXPECTED_ROW_COUNT = 2


@pytest.fixture
def ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    monkeypatch.setattr(trace_recorder, "_recorder", NoOpTraceRecorder())
    configure(True, str(tmp_path / "traces"))
    return {}


def _start(ctx: dict[str, Any], question: str) -> None:
    ctx["ref"] = trace_recorder.get_recorder().start_run(question)
    ctx["sequence"] = 1


def _record(ctx: dict[str, Any], kind: str, step_id: str, **payload: Any) -> None:
    ref = ctx["ref"]
    ctx["sequence"] += 1
    event = Event(
        kind=kind,
        run_id=ref.run_id,
        trace_id=ref.trace_id,
        sequence=ctx["sequence"],
        step_id=step_id,
        payload=payload,
    )
    trace_recorder.get_recorder().record(event)


def _graph(ctx: dict[str, Any]) -> Dataset:
    if "graph" not in ctx:
        dataset = Dataset(default_union=True)
        dataset.parse(data=ctx["export"]["trig"], format="trig")
        ctx["graph"] = dataset
    return ctx["graph"]


def _step(ctx: dict[str, Any], step_id: str) -> URIRef:
    return _graph(ctx).value(predicate=KAIQ.stepId, object=Literal(step_id))


# --- Given -------------------------------------------------------------------


@given("a recorded run with a planned step, a started step and a completed step")  # noqa: V103
def run_with_three_step_states(ctx: dict[str, Any]) -> None:
    _start(ctx, "How many classes are there?")
    _record(
        ctx,
        "step_planned",
        "step-1",
        objective="Resolve the entity",
        natural_language="Which classes are there?",
    )
    _record(ctx, "step_started", "step-2")
    _record(ctx, "step_completed", "step-3")
    trace_recorder.get_recorder().finish(ctx["ref"])


@given(  # noqa: V103
    parsers.parse(
        'a recorded run whose completed step ran query "{query}" returning {rows:d} rows '
        'binding "{variable}" to "{value}"'
    )
)
def run_with_query_result(
    ctx: dict[str, Any], query: str, rows: int, variable: str, value: str
) -> None:
    _start(ctx, "Which classes are there?")
    _record(
        ctx,
        "step_completed",
        "step-1",
        query_id="query-1",
        query=query,
        result_id="result-1",
        row_count=rows,
        domain_bindings=[{"variable": variable, "value": value}],
    )
    trace_recorder.get_recorder().finish(ctx["ref"])


@given("a recorded run in which two events share an event id")  # noqa: V103
def run_with_duplicate_event_id(ctx: dict[str, Any]) -> None:
    _start(ctx, "How many classes are there?")
    ref = ctx["ref"]
    for kind, sequence in (("step_planned", 2), ("step_started", 3)):
        trace_recorder.get_recorder().record(
            Event(
                kind=kind,
                run_id=ref.run_id,
                trace_id=ref.trace_id,
                sequence=sequence,
                step_id="step-1",
                event_id="event-shared",
            )
        )
    trace_recorder.get_recorder().finish(ref)


# --- When --------------------------------------------------------------------


@when("the provenance of that run is exported")  # noqa: V103
def export_provenance(ctx: dict[str, Any]) -> None:
    ctx["export"] = mcp_context.query_trace(ctx["ref"].run_id, export=True)


# --- Then --------------------------------------------------------------------


@then("the run is exported as completed")  # noqa: V103
def run_is_completed(ctx: dict[str, Any]) -> None:
    run_uri = URIRef(f"urn:kaiq:run:{ctx['ref'].run_id}")
    assert _graph(ctx).value(run_uri, KAIQ.status) == KAIQ.completed


@then("the planned step is exported as planned")  # noqa: V103
def planned_step_is_planned(ctx: dict[str, Any]) -> None:
    assert _graph(ctx).value(_step(ctx, "step-1"), KAIQ.status) == KAIQ.Planned


@then("the started step is exported as running")  # noqa: V103
def started_step_is_running(ctx: dict[str, Any]) -> None:
    assert _graph(ctx).value(_step(ctx, "step-2"), KAIQ.status) == KAIQ.Running


@then("the completed step is exported as completed")  # noqa: V103
def completed_step_is_completed(ctx: dict[str, Any]) -> None:
    assert _graph(ctx).value(_step(ctx, "step-3"), KAIQ.status) == KAIQ.completed


@then("the planned step keeps its objective and its natural language question")  # noqa: V103
def planned_step_keeps_its_question(ctx: dict[str, Any]) -> None:
    step = _step(ctx, "step-1")
    assert _graph(ctx).value(step, KAIQ.objective) == Literal("Resolve the entity")
    assert _graph(ctx).value(step, KAIQ.naturalLanguageEquivalent) == Literal(
        "Which classes are there?"
    )


@then("the completed step used that query")  # noqa: V103
def completed_step_used_query(ctx: dict[str, Any]) -> None:
    graph = _graph(ctx)
    query = graph.value(_step(ctx, "step-1"), PROV.used)
    assert graph.value(query, KAIQ.queryText) == Literal("SELECT * WHERE {}")


@then("the result of the completed step has 2 rows")  # noqa: V103
def result_has_two_rows(ctx: dict[str, Any]) -> None:
    graph = _graph(ctx)
    result = graph.value(_step(ctx, "step-1"), PROV.generated)
    assert graph.value(result, KAIQ.rowCount).toPython() == EXPECTED_ROW_COUNT


@then(parsers.parse('the result binds "{variable}" to "{value}"'))  # noqa: V103
def result_binds_variable(ctx: dict[str, Any], variable: str, value: str) -> None:
    graph = _graph(ctx)
    result = graph.value(_step(ctx, "step-1"), PROV.generated)
    binding = graph.value(result, KAIQ.hasBinding)
    assert graph.value(binding, KAIQ.variable) == Literal(variable)
    assert graph.value(binding, KAIQ.referencesResource) == URIRef(value)


@then(parsers.parse('the export is refused with the error "{error}"'))  # noqa: V103
def export_is_refused(ctx: dict[str, Any], error: str) -> None:
    assert ctx["export"] == {"error": "invalid_trace", "errors": [error]}
