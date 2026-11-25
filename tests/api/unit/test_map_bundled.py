"""Leaflet ships inside ster, so the map page loads it without the network."""

from __future__ import annotations

from unittest.mock import patch

from ster.viz_map import geo_map_html

SCRIPT_IS_LONGER_THAN = 100_000  # characters: the real library, not a stand-in
STYLE_IS_LONGER_THAN = 1_000


def test_the_map_inlines_its_shipped_leaflet_without_the_network_regression() -> None:
    # Root cause: Leaflet was a <script src> on unpkg.com; a network that blocks it left a map page that
    # could not draw at all.
    with patch(
        "ster.viz_shared.urllib.request.urlopen", side_effect=AssertionError("network used")
    ):
        page = geo_map_html.render_map_html("SELECT * WHERE {}")

    assert "unpkg.com" not in page
    assert "<script>/* @preserve\n * Leaflet 1.9.4" in page
    assert "leaflet-control-layers-toggle" in page
    assert len(page) > SCRIPT_IS_LONGER_THAN + STYLE_IS_LONGER_THAN


def test_the_layers_button_is_drawn_without_an_image_file() -> None:
    tags = geo_map_html._leaflet_tags()

    assert "data:image/svg+xml" in tags
    assert "layers.png" not in tags.split("</style>", 1)[1]


def test_the_map_falls_back_to_the_cdn_when_the_shipped_copy_is_missing() -> None:
    with patch.object(geo_map_html, "bundled_text", return_value=None):
        tags = geo_map_html._leaflet_tags()

    assert tags == (
        '<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">\n'
        '<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>'
    )


def test_the_map_falls_back_to_the_cdn_when_only_the_stylesheet_is_missing() -> None:
    real = geo_map_html.bundled_text
    with patch.object(
        geo_map_html, "bundled_text", side_effect=lambda f: None if f.endswith(".css") else real(f)
    ):
        tags = geo_map_html._leaflet_tags()

    assert "unpkg.com/leaflet@1.9.4/dist/leaflet.js" in tags
