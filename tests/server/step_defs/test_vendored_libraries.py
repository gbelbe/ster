"""BDD step definitions for tests/features/server/vendored_libraries.feature."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from pytest_bdd import given, scenarios, then, when

from ster import paths, viz_shared
from ster.viz_vowl import _js_assets

scenarios("../../features/server/vendored_libraries.feature")

DOWNLOADED = "/* the downloaded library */"


@pytest.fixture
def ctx(tmp_path, monkeypatch) -> dict[str, Any]:
    """The patches a scenario asks for, entered at the When step; the cache is a fresh folder."""
    monkeypatch.setenv(paths.CACHE_HOME_ENV, str(tmp_path))
    return {"patches": [], "home": tmp_path, "downloads": 0}


def _answering(body: bytes) -> MagicMock:
    response = MagicMock()
    response.read.return_value = body
    response.__enter__ = lambda s: s
    response.__exit__ = MagicMock(return_value=False)
    return response


@given("the network refuses every download")  # noqa: V103
def network_refuses(ctx: dict[str, Any]) -> None:
    ctx["urlopen"] = MagicMock(side_effect=OSError("blocked"))


@given("ster has no copy of the d3-path library")  # noqa: V103
def no_copy(ctx: dict[str, Any]) -> None:
    ctx["patches"].append(patch("ster.viz_vowl._js_assets.bundled_text", return_value=None))


@given("the download site answers with the library")  # noqa: V103
def site_answers(ctx: dict[str, Any]) -> None:
    ctx["urlopen"] = MagicMock(return_value=_answering(DOWNLOADED.encode()))


@when("the page asks for the d3-path library")  # noqa: V103
def page_asks(ctx: dict[str, Any]) -> None:
    ctx["patches"] += [
        patch("ster.viz_vowl._js_assets.urllib.request.urlopen", ctx["urlopen"]),
    ]
    for each in ctx["patches"]:
        each.start()
    try:
        ctx["tag"] = _js_assets._d3_path_script_tag()
    finally:
        for each in ctx["patches"]:
            each.stop()


@when("a file ster does not ship is asked for")  # noqa: V103
def missing_file_asked(ctx: dict[str, Any]) -> None:
    ctx["text"] = viz_shared.bundled_text("vendored/assets/no-such-library.js")


@then("the page carries the library itself")  # noqa: V103
def carries_library(ctx: dict[str, Any]) -> None:
    assert ctx["tag"].startswith("<script>")
    assert ctx["tag"].endswith("</script>")
    assert _js_assets._D3_PATH_CDN not in ctx["tag"]
    assert "d3-path" in ctx["tag"]


@then("nothing was downloaded")  # noqa: V103
def nothing_downloaded(ctx: dict[str, Any]) -> None:
    ctx["urlopen"].assert_not_called()


@then("the page carries the downloaded library")  # noqa: V103
def carries_download(ctx: dict[str, Any]) -> None:
    assert ctx["tag"] == f"<script>{DOWNLOADED}</script>"


@then("the library is kept for the next time")  # noqa: V103
def library_kept(ctx: dict[str, Any]) -> None:
    kept = list(ctx["home"].rglob(_js_assets._D3_PATH_CACHE_FILE))
    assert [path.read_text() for path in kept] == [DOWNLOADED]


@then("the page is given the download address instead")  # noqa: V103
def given_address(ctx: dict[str, Any]) -> None:
    assert ctx["tag"] == f'<script src="{_js_assets._D3_PATH_CDN}"></script>'


@then("there is no text")  # noqa: V103
def no_text(ctx: dict[str, Any]) -> None:
    assert ctx["text"] is None
