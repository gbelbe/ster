"""BDD step definitions for tests/features/tui/busy_spinner.feature."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from ster import store
from ster.tui.app import OntologyApp

from ..unit.test_tui_data import DEMO

pytestmark = pytest.mark.tui  # noqa: V107  # pytest reads it

scenarios("../../features/tui/busy_spinner.feature")

SIZE = (120, 40)


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {"steps": []}


def _play(ctx: dict[str, Any]) -> None:
    """Run the queued steps in one session, then capture what the Thens need."""
    if ctx.get("played"):
        return
    app = OntologyApp(store.load(DEMO), source="demo.ttl")

    async def scenario() -> None:
        async with app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            for step in ctx["steps"]:
                await step(app, pilot)
            ctx.update(
                running=app.is_running,
                timer=app._busy_timer,
                frame=app._spinner_frame,
            )

    asyncio.run(scenario())
    ctx["played"] = True


@given("the ontology browser is open with a save running")  # noqa: V103
def with_a_save(ctx: dict[str, Any]) -> None:
    async def step(app, pilot):
        app._begin_activity("save", "Saving")
        ctx["frame_before"] = app._spinner_frame

    ctx["steps"].append(step)


@given("the ontology browser is open with nothing running")  # noqa: V103
def with_nothing(ctx: dict[str, Any]) -> None:
    pass  # _play opens the browser; nothing to queue


@when("the busy overlay disappears and the spinner ticks")  # noqa: V103
def overlay_gone(ctx: dict[str, Any]) -> None:
    async def step(app, pilot):
        app.query_one("#busy").remove()
        await pilot.pause()
        app._render_busy()

    ctx["steps"].append(step)


@when("the spinner ticks")  # noqa: V103
def ticks(ctx: dict[str, Any]) -> None:
    async def step(app, pilot):
        app._render_busy()

    ctx["steps"].append(step)


@then("the browser is still running")  # noqa: V103
def still_running(ctx: dict[str, Any]) -> None:
    _play(ctx)
    assert ctx["running"] is True


@then("the spinner has stopped")  # noqa: V103
def stopped(ctx: dict[str, Any]) -> None:
    _play(ctx)
    assert ctx["timer"] is None


@then("the spinner is still running")  # noqa: V103
def still_ticking(ctx: dict[str, Any]) -> None:
    _play(ctx)
    assert ctx["timer"] is not None


@then("the spinner moves to its next frame")  # noqa: V103
def next_frame(ctx: dict[str, Any]) -> None:
    _play(ctx)
    assert ctx["frame"] == (ctx["frame_before"] + 1) % len(OntologyApp._SPINNER)
