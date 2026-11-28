"""A new SHACL rule goes to the nearest shapes file of the project; the user chooses when several are as near."""

from __future__ import annotations

from pathlib import Path

import pytest
from textual.widgets import Button

from ster import store
from ster.tui.app import OntologyApp
from ster.tui.choice_modal import ChoiceModal

from .test_tui_app import ZOO, _action_field, _enforce_field, _run
from .test_tui_data import DEMO

pytestmark = [pytest.mark.tui, pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

HEADER = "@prefix sh: <http://www.w3.org/ns/shacl#> .\n"
RULE = f"sh:path <{ZOO}hasOwner>"


def _shapes(folder: Path, name: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text(HEADER, encoding="utf-8")
    return path


def _app(tmp_path: Path) -> tuple[OntologyApp, Path]:
    src = tmp_path / "o.ttl"
    src.write_text(DEMO.read_text(encoding="utf-8"), encoding="utf-8")
    return OntologyApp(store.load(src), source="o.ttl", path=src), src


async def _enforce(app: OntologyApp, pilot) -> None:  # noqa: ANN001
    app._show(ZOO + "hasOwner")
    await pilot.pause()
    app._run_field_action(_enforce_field())
    await pilot.pause()


def test_a_rule_goes_to_the_nearest_shapes_file_not_to_a_new_sibling(tmp_path: Path) -> None:
    near = _shapes(tmp_path, "team.shapes.ttl")
    far = _shapes(tmp_path / "deep", "far.shapes.ttl")

    async def scenario() -> None:
        app, src = _app(tmp_path)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            await _enforce(app, pilot)
            assert RULE in near.read_text(encoding="utf-8")
            assert RULE not in far.read_text(encoding="utf-8")
            assert not src.with_name("o.shapes.ttl").exists()

    _run(scenario)


def test_equally_near_shapes_files_make_the_app_ask_which_takes_the_rule(tmp_path: Path) -> None:
    first = _shapes(tmp_path / "a", "x.shapes.ttl")
    second = _shapes(tmp_path / "b", "y.shapes.ttl")

    async def scenario() -> None:
        app, _ = _app(tmp_path)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            await _enforce(app, pilot)
            assert isinstance(app.screen, ChoiceModal)
            labels = [str(b.label) for b in app.screen.query(Button)]
            assert labels == [str(Path("a") / "x.shapes.ttl"), str(Path("b") / "y.shapes.ttl")]
            assert RULE not in first.read_text(encoding="utf-8") + second.read_text(
                encoding="utf-8"
            )  # nothing yet
            app.screen.query_one("#opt-1", Button).press()
            await pilot.pause()
            assert RULE in second.read_text(encoding="utf-8")
            assert RULE not in first.read_text(encoding="utf-8")

    _run(scenario)


def test_leaving_the_choice_writes_no_rule(tmp_path: Path) -> None:
    first = _shapes(tmp_path / "a", "x.shapes.ttl")
    second = _shapes(tmp_path / "b", "y.shapes.ttl")

    async def scenario() -> None:
        app, _ = _app(tmp_path)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            await _enforce(app, pilot)
            await pilot.press("escape")
            await pilot.pause()
            assert not isinstance(app.screen, ChoiceModal)
            assert first.read_text(encoding="utf-8") == HEADER
            assert second.read_text(encoding="utf-8") == HEADER

    _run(scenario)


def test_removing_a_rule_finds_it_in_whichever_shapes_file_holds_it(tmp_path: Path) -> None:
    holder = _shapes(tmp_path / "rules", "team.shapes.ttl")

    async def scenario() -> None:
        app, _ = _app(tmp_path)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            await _enforce(app, pilot)
            assert RULE in holder.read_text(encoding="utf-8")
            app._run_field_action(_action_field("unenforce_shacl"))
            await pilot.pause()
            assert RULE not in holder.read_text(encoding="utf-8")

    _run(scenario)


def test_a_config_tab_rule_goes_to_the_nearest_shapes_file_too(tmp_path: Path) -> None:
    near = _shapes(tmp_path, "team.shapes.ttl")

    async def scenario() -> None:
        from ster.tui.config_modal import EnforceShaclRequested

        app, src = _app(tmp_path)
        pred = "http://purl.org/dc/terms/creator"
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            app.on_enforce_shacl_requested(EnforceShaclRequested(pred, "creator", True, "ontology"))
            await pilot.pause()
            assert f"sh:path <{pred}>" in near.read_text(encoding="utf-8")
            assert not src.with_name("o.shapes.ttl").exists()
            app.on_enforce_shacl_requested(
                EnforceShaclRequested(pred, "creator", False, "ontology")
            )
            await pilot.pause()
            assert pred not in near.read_text(encoding="utf-8")

    _run(scenario)
