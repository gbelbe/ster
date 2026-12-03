"""BDD step definitions for scan-on-open (the Problems fix-it worklist)."""

from __future__ import annotations

import asyncio

import pytest
from pytest_bdd import given, scenarios, then, when
from textual.widgets import Button, Static

from ster import server_settings, store
from ster.model import LabelType
from ster.plugins.semanticlint import config
from ster.tui.app import OntologyApp
from ster.tui.plugins.semanticlint_ui.problems_modal import ProblemRow, ProblemsModal
from tests.support.broken_link import BAD_LINK_ISSUE, BROKEN_LINK_TTL
from tests.support.turtle_lsp_codes import _codes

pytestmark = pytest.mark.tui

scenarios("../../features/tui/scan_on_open.feature")

DUP_LABEL_TTL = """\
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix ex: <http://ex.org/> .
ex:Scheme a skos:ConceptScheme ; skos:hasTopConcept ex:Dog .
ex:Dog a skos:Concept ; skos:inScheme ex:Scheme ; skos:topConceptOf ex:Scheme ;
  skos:prefLabel "Dog"@en ; skos:altLabel "Dog"@en .
"""

CLEAN_TTL = """\
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix ex: <http://ex.org/> .
ex:Scheme a skos:ConceptScheme ; skos:hasTopConcept ex:Dog .
ex:Dog a skos:Concept ; skos:inScheme ex:Scheme ; skos:topConceptOf ex:Scheme ;
  skos:prefLabel "Dog"@en .
"""


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    from ster.nav import prefs

    monkeypatch.setattr(prefs, "_prefs_path", lambda: tmp_path / "prefs.json")
    monkeypatch.setattr(prefs, "_lang_prefs_path", lambda: tmp_path / "lang.json")
    monkeypatch.setattr(prefs, "_configured_langs_path", lambda: tmp_path / "clangs.json")
    monkeypatch.setattr(server_settings, "_SERVER_CONFIG_FILE", tmp_path / "server_config.json")
    monkeypatch.setattr(server_settings, "_TOKEN_FILE", tmp_path / "api_token")
    monkeypatch.setattr(config, "_config_path", lambda: tmp_path / "quality.json")
    return {"dir": tmp_path}


def _write(ctx, ttl: str) -> None:
    src = ctx["dir"] / "onto.ttl"
    src.write_text(ttl, encoding="utf-8")
    ctx["path"] = src


# ── Given ───────────────────────────────────────────────────────────────────────


@given("the semanticlint plugin is enabled")
def _enable_plugin(ctx) -> None:
    from ster.plugins import state

    state.set_enabled("semanticlint", True)


@given('"check file on open" is turned off')
def _turn_off(ctx) -> None:
    config.set_feature("check_on_open", False)


@given("an ontology file that has a duplicate-label error")
def _dup_file(ctx) -> None:
    if "skos-label-overlap" not in _codes():  # ships in a later turtle-lsp release
        pytest.skip("this turtle-lsp has no skos-label-overlap code yet")
    _write(ctx, DUP_LABEL_TTL)


@given("an ontology file with no blocking errors")
def _clean_file(ctx) -> None:
    _write(ctx, CLEAN_TTL)


@given("an ontology file with a link to an address that nothing defines")  # noqa: V103  # pytest-bdd reads it
def _broken_link_file(ctx, monkeypatch) -> None:
    _write(ctx, BROKEN_LINK_TTL)
    # The scan itself is covered above; this fixes the one finding the steps below act on.
    monkeypatch.setattr(OntologyApp, "_blocking_errors", lambda self: [dict(BAD_LINK_ISSUE)])


@given("I have opened it in the TUI")
def _opened(ctx, settle) -> None:
    # Delegates to the When step, so it needs the same fixture injected.
    _open(ctx, settle)


# ── When ────────────────────────────────────────────────────────────────────────


@when("I open it in the TUI")
def _open(ctx, settle) -> None:
    app = OntologyApp(store.load(ctx["path"]), source="onto.ttl", path=ctx["path"])
    ctx["app"] = app

    async def scenario() -> None:
        async with app.run_test(size=(120, 40)) as pilot:
            # Wait for the scan to have *decided*, then only wait for a modal
            # when one is actually coming. Polling for the modal unconditionally
            # cost the full 15s deadline in every scenario whose correct outcome
            # is "no modal" — two of them, 31s of the suite spent proving
            # negatives. Once the scan has settled the answer is already known,
            # so a clean file needs no wait at all and a dirty one keeps its
            # full slack.
            await settle(pilot, lambda: _scan_settled(app))
            if _errors_found(app):
                assert await settle(pilot, lambda: isinstance(app.screen, ProblemsModal))
                # The screen is active before its rows mount, and the next line
                # counts rows — so waiting on the screen alone returned a modal
                # that was open and empty, and the count asserted 0 == 1.
                await settle(pilot, lambda: bool(app.screen.query(ProblemRow)))
            ctx["modal_open"] = isinstance(app.screen, ProblemsModal)
            ctx["rows"] = len(app.screen.query(ProblemRow)) if ctx["modal_open"] else 0

    asyncio.run(scenario())


def _scan_settled(app) -> bool:
    """True once scan-on-open can no longer change what is on screen.

    Either the lint has been computed — so the decision is made — or the feature
    is off, in which case the hook returned without computing anything and no
    modal is ever coming.
    """
    from ster.plugins.semanticlint import config

    return bool(app._lint_computed) or not config.feature_enabled("check_on_open")


def _errors_found(app) -> bool:
    """Whether a Problems modal is on its way. Reads the cached lint, so free."""
    from ster.plugins.semanticlint import config

    return bool(config.feature_enabled("check_on_open") and app._blocking_errors())


@when("I apply the inline fix")
def _apply(ctx, settle) -> None:
    app = OntologyApp(store.load(ctx["path"]), source="onto.ttl", path=ctx["path"])
    ctx["app"] = app

    async def scenario() -> None:
        async with app.run_test(size=(120, 40)) as pilot:
            await settle(
                pilot,
                lambda: (
                    isinstance(app.screen, ProblemsModal) and bool(app.screen.query(".problem-fix"))
                ),
            )
            app.screen.query_one(".problem-fix", Button).press()
            ctx["closed"] = await settle(pilot, lambda: not isinstance(app.screen, ProblemsModal))
            dog = app.tax.concepts["http://ex.org/Dog"]
            ctx["alts"] = [lbl.value for lbl in dog.labels if lbl.type == LabelType.ALT]

    asyncio.run(scenario())


def _type_into_the_field(ctx, settle, address: str, *, press_enter: bool) -> None:
    """Open the file, type *address* into the field the modal focuses, optionally press Enter."""
    from textual.widgets import Input

    app = OntologyApp(store.load(ctx["path"]), source="onto.ttl", path=ctx["path"])
    ctx["app"] = app

    async def scenario() -> None:
        async with app.run_test(size=(120, 40)) as pilot:
            ready = await settle(pilot, lambda: bool(app.screen.query(".problem-edit")))
            assert ready, "the Problems modal never rendered its edit field"
            field = app.screen.query_one(Input)
            focused = await settle(pilot, lambda: app.focused is field)
            assert focused  # no Tab needed
            ctx["prefill"] = field.value
            field.value = address
            if press_enter:
                await pilot.press("enter")
                await settle(
                    pilot,
                    lambda: (
                        not isinstance(app.screen, ProblemsModal)
                        or bool(app.screen.query(".problem-failed"))
                    ),
                )
            ctx["closed"] = not isinstance(app.screen, ProblemsModal)
            ctx["related"] = list(app.tax.concepts["http://ex.org/Dog"].related)
            if not ctx["closed"]:
                ctx["status"] = str(app.screen.query_one(".problem-status", Static).render())

    asyncio.run(scenario())


@when("I open it and type the address of an existing concept into the focused field")  # noqa: V103  # pytest-bdd reads it
def _type_existing(ctx, settle) -> None:
    ctx["address"] = "http://ex.org/Cat"


@when("I open it and type another address that nothing defines")  # noqa: V103  # pytest-bdd reads it
def _type_undefined(ctx, settle) -> None:
    ctx["address"] = "http://ex.org/Nothing"


@when("I press Enter")  # noqa: V103  # pytest-bdd reads it
def _press_enter(ctx, settle) -> None:
    _type_into_the_field(ctx, settle, ctx["address"], press_enter=True)


# ── Then ────────────────────────────────────────────────────────────────────────


@then("the Problems modal lists 1 error")  # noqa: V103  # pytest-bdd reads it
def _lists_one(ctx) -> None:
    assert ctx["modal_open"] is True
    assert ctx["rows"] == 1


@then("no Problems modal appears")  # noqa: V103  # pytest-bdd reads it
def _no_modal(ctx) -> None:
    assert ctx["modal_open"] is False


@then("the duplicate label is removed")  # noqa: V103  # pytest-bdd reads it
def _removed(ctx) -> None:
    assert "Dog" not in ctx["alts"]


@then("the Problems modal closes")
def _closed(ctx) -> None:
    assert ctx["closed"] is True


@then("the link points to that concept")  # noqa: V103  # pytest-bdd reads it
def _repointed(ctx) -> None:
    assert ctx["prefill"] == ""  # nothing is offered that the validator would refuse
    assert ctx["related"] == ["http://ex.org/Cat"]


@then("the row stays open and says which address is not loaded")  # noqa: V103  # pytest-bdd reads it
def _refused(ctx) -> None:
    assert ctx["closed"] is False
    assert "references unloaded URI" in ctx["status"]
    assert "http://ex.org/Nothing" in ctx["status"]
