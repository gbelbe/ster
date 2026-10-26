"""The charts tool: it passes the conformance suite, and says what it offers and why it refuses."""

from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

import pytest

from ster.result_profile import profile_of
from ster.viz_charts.tool import ASSETS, ChartsTool
from ster.viz_kit.testing import VizToolConformance
from ster.viz_tool import ViewRequest
from tests.support.fake_viz import RecordingHost

BASE = "https://ster.example.org"
CHART = "chart"
SPARQL = "SELECT ?brand (COUNT(?s) AS ?n) WHERE { ?s a ?brand } GROUP BY ?brand"
COUNTS = (["brand", "n"], [["A", "30"], ["B", "13"], ["C", "4"]])


class TestCharts(VizToolConformance):
    tool = "charts"


def _offer(columns, rows, **options):
    return ChartsTool().offer(profile_of(columns, rows), ViewRequest(SPARQL, BASE, options))


def test_a_count_per_category_is_offered_with_the_chart_to_start_from() -> None:
    offer = _offer(*COUNTS)
    link = urlsplit(offer.url)

    assert (offer.count, link.netloc, link.path) == (3, "ster.example.org", "/views/charts/")
    assert parse_qs(link.query) == {"q": [SPARQL], CHART: ["bar"]}


def test_a_chart_the_caller_asks_for_wins_when_it_fits() -> None:
    assert parse_qs(urlsplit(_offer(*COUNTS, chart="donut").url).query)[CHART] == ["donut"]


def test_a_chart_the_caller_asks_for_is_ignored_when_it_does_not_fit() -> None:
    assert parse_qs(urlsplit(_offer(*COUNTS, chart="scatter").url).query)[CHART] == ["bar"]


def test_a_trailing_slash_on_the_base_url_makes_no_double_slash() -> None:
    offer = ChartsTool().offer(profile_of(*COUNTS), ViewRequest(SPARQL, BASE + "/"))

    assert offer.url is not None and offer.url.startswith(BASE + "/views/charts/?")


def test_names_alone_are_refused_with_what_would_fix_it() -> None:
    offer = _offer(["store"], [["A"], ["B"]])

    assert offer.url is None
    assert offer.reason is not None and "groups and counts" in offer.reason


def test_a_result_with_no_rows_is_refused() -> None:
    assert _offer(["brand", "n"], []).url is None


def test_the_page_carries_its_query_and_the_chart_in_attributes_not_as_markup() -> None:
    host = RecordingHost()
    ChartsTool().mount(host)

    page = host.pages["/"](
        type("R", (), {"query": {"q": 'a"><script>x</script>', CHART: "bar"}, "embed": False})()
    )

    assert "<script>x</script>" not in page
    assert 'data-chart="bar"' in page
    assert 'data-query="a&quot;&gt;&lt;script&gt;x&lt;/script&gt;"' in page


def test_the_embedded_page_drops_its_chrome() -> None:
    host = RecordingHost()
    ChartsTool().mount(host)

    assert '<body class="embed">' in host.render("/", embed=True)
    assert '<body class="">' in host.render("/")


def test_the_page_loads_only_assets_the_tool_ships() -> None:
    host = RecordingHost()
    ChartsTool().mount(host)
    page = host.render("/")

    assert host.asset_dirs == [ASSETS]
    for name in ("charts.css", "chart.umd.min.js", "charts_core.js", "charts.js"):
        assert f"/views/charts/assets/{name}" in page
        assert (ASSETS / name).is_file()


@pytest.mark.parametrize("asset", ["charts_core.js", "charts.js"])
def test_the_scripts_parse(asset: str) -> None:
    import shutil  # noqa: PLC0415
    import subprocess  # noqa: PLC0415

    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")

    done = subprocess.run(
        [node, "--check", str(ASSETS / asset)], capture_output=True, text=True, check=False
    )

    assert done.returncode == 0, done.stderr
