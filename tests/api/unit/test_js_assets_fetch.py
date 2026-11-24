"""The vendored JS script-tag helpers: the copy shipped inside ster first, a download only without it."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from ster.viz_vowl import _js_assets

LIBRARIES = [
    ("_cytoscape_script_tag", "_CY_CDN"),
    ("_d3_hierarchy_script_tag", "_D3_HIERARCHY_CDN"),
    ("_d3_path_script_tag", "_D3_PATH_CDN"),
    ("_d3_shape_script_tag", "_D3_SHAPE_CDN"),
    ("_layout_base_script_tag", "_LAYOUT_BASE_CDN"),
    ("_cose_base_script_tag", "_COSE_BASE_CDN"),
    ("_fcose_script_tag", "_FCOSE_CDN"),
    ("_expand_collapse_script_tag", "_EXPAND_COLLAPSE_CDN"),
]
A_REAL_LIBRARY_IS_LONGER_THAN = 1000  # characters: not an empty stand-in


@pytest.mark.parametrize("func_name,cdn_attr", LIBRARIES)
def test_script_tag_fetches_and_caches_when_the_shipped_copy_is_missing(
    tmp_path, func_name, cdn_attr
):
    """Without the copy shipped inside ster, the library is downloaded, written to the cache dir, and
    the returned tag inlines its contents (not just a src= to the CDN)."""
    with (
        patch("ster.viz_vowl._js_assets.bundled_text", return_value=None),
        patch("ster.viz_vowl._query_result.Path.home", return_value=tmp_path),
    ):
        response = MagicMock()
        response.read.return_value = b"/* fake lib body */"
        response.__enter__ = lambda s: s
        response.__exit__ = MagicMock(return_value=False)
        with patch("ster.viz_vowl._js_assets.urllib.request.urlopen", return_value=response):
            tag = getattr(_js_assets, func_name)()

    assert "<script>" in tag
    assert "/* fake lib body */" in tag
    assert getattr(_js_assets, cdn_attr) not in tag  # inlined, not a src= reference


@pytest.mark.parametrize("func_name,cdn_attr", LIBRARIES)
def test_a_first_run_needs_no_network_because_the_library_ships_with_ster_regression(
    tmp_path, func_name, cdn_attr
):
    # Root cause: every library was downloaded on first use, so a machine whose network blocks the CDN got a
    # broken graph (the page then asked the CDN itself, and failed the same way). They now ship in the package.
    with (
        patch("ster.viz_vowl._query_result.Path.home", return_value=tmp_path),
        patch(
            "ster.viz_vowl._js_assets.urllib.request.urlopen",
            side_effect=AssertionError("the network was used"),
        ),
    ):
        tag = getattr(_js_assets, func_name)()

    assert tag.startswith("<script>")
    assert tag.endswith("</script>")
    assert len(tag) > A_REAL_LIBRARY_IS_LONGER_THAN
    assert getattr(_js_assets, cdn_attr) not in tag
    assert list(tmp_path.rglob("*.js")) == []  # nothing was cached either


def test_a_failed_download_without_the_shipped_copy_hands_the_page_the_cdn_address(tmp_path):
    with (
        patch("ster.viz_vowl._js_assets.bundled_text", return_value=None),
        patch("ster.viz_vowl._query_result.Path.home", return_value=tmp_path),
        patch("ster.viz_vowl._js_assets.urllib.request.urlopen", side_effect=OSError("blocked")),
    ):
        tag = _js_assets._d3_path_script_tag()

    assert tag == f'<script src="{_js_assets._D3_PATH_CDN}"></script>'
