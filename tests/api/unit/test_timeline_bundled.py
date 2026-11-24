"""vis-timeline ships inside ster, so the timeline page needs no download."""

from __future__ import annotations

from unittest.mock import patch

from ster.viz_timeline import timeline_html

SCRIPT_IS_LONGER_THAN = 100_000  # characters: the real library, not a stand-in
STYLE_IS_LONGER_THAN = 1_000


def test_the_timeline_inlines_its_shipped_library_without_the_network_regression() -> None:
    # Root cause: vis-timeline was fetched from a CDN on first use; a network that blocks it left no timeline.
    with patch(
        "ster.viz_shared.urllib.request.urlopen", side_effect=AssertionError("network used")
    ):
        script = timeline_html._vis_script_tag()
        style = timeline_html._vis_style_tag()

    assert script.startswith("<script>")
    assert timeline_html._VIS_JS_CDN not in script
    assert len(script) > SCRIPT_IS_LONGER_THAN
    assert style.startswith("<style>")
    assert timeline_html._VIS_CSS_CDN not in style
    assert len(style) > STYLE_IS_LONGER_THAN
