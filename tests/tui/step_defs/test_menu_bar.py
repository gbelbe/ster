"""BDD step definitions for tests/features/tui/menu_bar.feature."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster import store
from ster.nav.actions import ACTIONS, Menu
from ster.tui.app import OntologyApp
from ster.tui.menu_bar import MenuBar, MenuDrop

from ..unit.test_tui_data import DEMO

scenarios("../../features/tui/menu_bar.feature")

SIZE = (120, 40)


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {"steps": [], "unavailable": set(), "ran": []}


@given("ster is showing an ontology")  # noqa: V103  # pytest-bdd step, collected by decorator
def showing_an_ontology(ctx: dict[str, Any]) -> None:
    ctx["taxonomy"] = store.load(DEMO)


@given(parsers.parse('the "{action}" action is not available'))  # noqa: V103  # pytest-bdd step, collected by decorator
def action_unavailable(ctx: dict[str, Any], action: str) -> None:
    ctx["unavailable"].add(action)


@when("F10 is pressed")  # noqa: V103  # pytest-bdd step, collected by decorator
def press_f10(ctx: dict[str, Any]) -> None:
    ctx["steps"].append(("press", "f10"))


@when("the right arrow is pressed")  # noqa: V103  # pytest-bdd step, collected by decorator
def press_right(ctx: dict[str, Any]) -> None:
    ctx["steps"].append(("press", "right"))


@when("the left arrow is pressed")  # noqa: V103  # pytest-bdd step, collected by decorator
def press_left(ctx: dict[str, Any]) -> None:
    ctx["steps"].append(("press", "left"))


@when(parsers.parse('"{key}" is pressed'))  # noqa: V103  # pytest-bdd step, collected by decorator
def press_key(ctx: dict[str, Any], key: str) -> None:
    ctx["steps"].append(("press", key))


@when("Escape is pressed")  # noqa: V103  # pytest-bdd step, collected by decorator
def press_escape(ctx: dict[str, Any]) -> None:
    ctx["steps"].append(("press", "escape"))


@when(parsers.parse('the title "{title}" is clicked'))  # noqa: V103  # pytest-bdd step, collected by decorator
def click_title(ctx: dict[str, Any], title: str) -> None:
    ctx["steps"].append(("click", title))


@when(parsers.parse('the entry "{label}" is chosen'))  # noqa: V103  # pytest-bdd step, collected by decorator
def choose_entry(ctx: dict[str, Any], label: str) -> None:
    ctx["steps"].append(("choose", label))


def _run(ctx: dict[str, Any]) -> dict[str, Any]:
    """Play the recorded steps against the app and report what the menu looked like at the end."""
    seen: dict[str, Any] = {}

    async def scenario() -> None:
        app = OntologyApp(ctx["taxonomy"], source="demo.ttl")
        real = app.check_action
        app.check_action = lambda action, params: (  # type: ignore[method-assign]
            False if action in ctx["unavailable"] else real(action, params)
        )

        async with app.run_test(size=SIZE) as pilot:
            await pilot.pause()
            for kind, what in ctx["steps"]:
                if kind == "press":
                    await pilot.press(what)
                elif kind == "click":
                    bar = app.query_one(MenuBar)
                    index = [m.value for m in Menu].index(what)
                    await pilot.click(MenuBar, offset=(bar.title_start(index) + 1, 0))
                else:
                    for spec in ACTIONS:  # note which action runs, instead of running it
                        setattr(
                            app, f"action_{spec.id}", lambda spec=spec: ctx["ran"].append(spec.id)
                        )
                    drop = app.query_one(MenuDrop)
                    drop.highlighted = [label for label, _action in _labels(drop)].index(what)
                    await pilot.press("enter")
                await pilot.pause()
            drop = app.query_one(MenuDrop)
            bar = app.query_one(MenuBar)
            seen["open"] = drop.has_class("open")
            seen["title"] = drop.border_title
            seen["bar_open"] = bar.opened
            seen["veiled"] = app.screen.has_class("menu-open")
            seen["underlined"] = [
                bar.render().plain[span.start]
                for span in bar.render().spans
                if "underline" in str(span.style)
            ]
            seen["entries"] = _labels(drop)
            seen["disabled"] = {_name(o.prompt): o.disabled for o in drop.options}
            seen["says"] = {_name(o.prompt): str(o.prompt) for o in drop.options}

    asyncio.run(scenario())
    return seen


def _name(prompt: Any) -> str:
    text = str(prompt).splitlines()[0]
    return text.rsplit("  ", 1)[0].strip() if "  " in text else text.strip()


def _labels(drop: MenuDrop) -> list[tuple[str, str]]:
    return [(_name(o.prompt), str(o.prompt)) for o in drop.options]


@pytest.fixture
def seen(ctx: dict[str, Any]) -> dict[str, Any]:
    return _run(ctx)


@then(parsers.parse("the {menu} menu is open"))  # noqa: V103  # pytest-bdd step, collected by decorator
def menu_is_open(seen: dict[str, Any], menu: str) -> None:
    assert seen["open"] is True
    assert seen["title"] == menu


@then("no menu is open")  # noqa: V103  # pytest-bdd step, collected by decorator
def no_menu_open(seen: dict[str, Any]) -> None:
    assert seen["open"] is False
    assert seen["bar_open"] is None


@then(parsers.parse('the menu lists "{label}" with the shortcut "{key}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def menu_lists(seen: dict[str, Any], label: str, key: str) -> None:
    line = next(full for name, full in seen["entries"] if name == label)
    assert line.endswith(key)


@then(parsers.parse('the action "{action}" has run'))  # noqa: V103  # pytest-bdd step, collected by decorator
def action_ran(seen: dict[str, Any], ctx: dict[str, Any], action: str) -> None:
    assert ctx["ran"] == [action]


@then(parsers.parse('the entry "{label}" is greyed out'))  # noqa: V103  # pytest-bdd step, collected by decorator
def entry_greyed(seen: dict[str, Any], label: str) -> None:
    assert seen["disabled"][label] is True


@then(parsers.parse('the entry "{label}" is not greyed out'))  # noqa: V103  # pytest-bdd step, collected by decorator
def entry_not_greyed(seen: dict[str, Any], label: str) -> None:
    assert seen["disabled"][label] is False


@then(parsers.parse('the entry "{label}" says "{reason}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def entry_says(seen: dict[str, Any], label: str, reason: str) -> None:
    assert reason in seen["says"][label]


@then(parsers.parse("the titles underline the letters {letters}"))  # noqa: V103  # pytest-bdd step, collected by decorator
def titles_underline(seen: dict[str, Any], letters: str) -> None:
    wanted = [part.strip().strip('"') for part in letters.replace(" and ", ", ").split(",")]
    assert seen["underlined"] == wanted


@then("the screen under the menu bar is veiled")  # noqa: V103  # pytest-bdd step, collected by decorator
def screen_veiled(seen: dict[str, Any]) -> None:
    assert seen["veiled"] is True


@then("the screen is not veiled")  # noqa: V103  # pytest-bdd step, collected by decorator
def screen_not_veiled(seen: dict[str, Any]) -> None:
    assert seen["veiled"] is False
