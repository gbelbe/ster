"""The busy spinner's timer can tick after the screen holding its overlay is gone; that must not crash the app."""

from __future__ import annotations

import asyncio

import pytest

from ster import store
from ster.tui.app import OntologyApp

from .test_tui_data import DEMO

pytestmark = pytest.mark.tui  # noqa: V107  # pytest reads it

SIZE = (120, 40)


def _app() -> OntologyApp:
    return OntologyApp(store.load(DEMO), source="demo.ttl")


def test_a_spinner_tick_after_the_overlay_is_gone_is_harmless_regression() -> None:
    """Root cause: the spinner timer outlived the screen holding #busy (a scan-on-open modal closing while a
    save ran), and its next tick raised NoMatches, which crashed the whole app. The tick now stops itself."""

    async def scenario() -> None:
        app = _app()
        async with app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            app._begin_activity("save", "Saving")
            assert app._busy_timer is not None
            app.query_one("#busy").remove()
            await pilot.pause()
            app._render_busy()  # the tick that used to raise
            assert app._busy_timer is None  # and it does not keep ticking for nothing

    asyncio.run(scenario())


def test_a_stray_tick_with_nothing_running_and_no_overlay_is_harmless() -> None:
    """The edge of the same bug: no activity, no overlay, no timer — a stray tick changes nothing."""

    async def scenario() -> None:
        app = _app()
        async with app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            app.query_one("#busy").remove()
            await pilot.pause()
            app._render_busy()
            assert app._busy_timer is None

    asyncio.run(scenario())


def test_a_tick_with_the_overlay_present_still_paints_the_spinner() -> None:
    async def scenario() -> None:
        app = _app()
        async with app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            app._begin_activity("save", "Saving")
            before = app._spinner_frame
            app._render_busy()
            assert app._spinner_frame == (before + 1) % len(app._SPINNER)
            app._end_activity("save")

    asyncio.run(scenario())
