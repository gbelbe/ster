"""BDD step definitions for tests/features/tui/key_catalog.feature."""

from __future__ import annotations

from typing import Any

import pytest
from pytest_bdd import parsers, scenarios, then, when

from ster.nav.actions import ActionSpec, duplicate_keys

scenarios("../../features/tui/key_catalog.feature")


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@when("the catalog of keyed actions is checked")  # noqa: V103  # pytest-bdd step, collected by decorator
def check_catalog(ctx: dict[str, Any]) -> None:
    ctx["twice"] = duplicate_keys()


@when(parsers.parse('a catalog gives the key "{key}" to two actions'))  # noqa: V103  # pytest-bdd step, collected by decorator
def catalog_with_clash(ctx: dict[str, Any], key: str) -> None:
    ctx["twice"] = duplicate_keys((ActionSpec("one", "One", key), ActionSpec("two", "Two", key)))


@then("no key is claimed by two actions")  # noqa: V103  # pytest-bdd step, collected by decorator
def none_twice(ctx: dict[str, Any]) -> None:
    assert ctx["twice"] == []


@then(parsers.parse('the key "{key}" is reported as claimed twice'))  # noqa: V103  # pytest-bdd step, collected by decorator
def reported(ctx: dict[str, Any], key: str) -> None:
    assert ctx["twice"] == [key]
