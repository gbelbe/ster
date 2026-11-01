"""The timeline page served at /views/timeline/, and the data route behind it.

Mirrors the map's own tests: the page is open and embeds its token, the API
route resolves URIs server-side, and the page's inline script must actually
parse — the trap `test_map_page_syntax` documents applies identically here,
since this is also a few hundred lines of JavaScript inside a Python string.
"""

from __future__ import annotations

import shutil
import subprocess
import textwrap
from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient

from ster import store
from ster.api import SSEBroadcaster, create_app
from ster.model import Label, LabelType, RDFClass, Taxonomy
from ster.viz_discovery import build_registry
from ster.viz_timeline.timeline_html import DEFAULT_TIMELINE_QUERY, render_timeline_html
from tests.support.rendered_page import main_inline_script

NS = "https://example.org/onto#"
TOKEN = "test-token"
PAGE = "/views/timeline/"
ITEMS = "/views/timeline/api/items"  # the data route the page asks
MIN_IDLE_CALLS = 4  # the app layer settles after load, filter, zoom and resize


def _taxonomy() -> Taxonomy:
    t = Taxonomy()
    t.namespace_bindings[""] = NS
    t.owl_classes[NS + "Event"] = RDFClass(
        uri=NS + "Event", labels=[Label(lang="en", value="Event", type=LabelType.PREF)]
    )
    return t


def _client() -> TestClient:
    app = create_app(
        _taxonomy(), TOKEN, SSEBroadcaster(), save_fn=lambda _t: None, viz_registry=build_registry()
    )
    return TestClient(app)


def test_timeline_route_returns_html() -> None:
    response = _client().get(PAGE)
    assert response.status_code == HTTPStatus.OK
    assert "text/html" in response.headers["content-type"]


def test_timeline_route_loads_without_a_token() -> None:
    """Same as /viz and /map: the page is open, its API calls carry the token."""
    assert _client().get(PAGE).status_code == HTTPStatus.OK


def test_timeline_route_renders_the_supplied_query() -> None:
    response = _client().get(PAGE, params={"q": "SELECT ?s WHERE { ?s ?p ?o }"})
    assert "SELECT ?s WHERE" in response.text


def test_timeline_starts_with_provenance_and_annotations_hidden() -> None:
    page = _client().get(PAGE).text
    assert 'id="toggle-auxiliary">Provenance &amp; annotations</button>' in page
    assert "state.showAuxiliary || !i.auxiliary" in page


def test_provenance_moments_carry_their_own_colour() -> None:
    """The class the server flags must reach an item, and the stylesheet must paint it."""
    page = _client().get(PAGE).text
    assert "item.provenance ? ' provenance' : ''" in page
    assert ".vis-item.provenance{" in page


def test_the_controls_are_in_english() -> None:
    """They were hard-coded French, never a locale — one button was already English."""
    page = _client().get(PAGE).text
    assert '<html lang="en">' in page
    for label in (">Fit to data<", ">Query<", ">Run<", ">Timeline<"):
        assert label in page, label
    for gone in ("Tout voir", "Requête", "Relancer", "Frise temporelle"):
        assert gone not in page, gone


def test_the_query_box_opens_on_a_single_click() -> None:
    """Toggling a class, because the box is hidden by the stylesheet: reading
    style.display back gives "" on the first click, so a read-and-flip handler
    wrote back the state it was already in and the button looked dead."""
    page = _client().get(PAGE).text
    assert "#qbox.open{display:block}" in page
    assert "el('qbox').classList.toggle('open')" in page


def test_lane_filters_are_chosen_not_hidden() -> None:
    """The map's model: picking a lane narrows to it, and every lane stays on
    screen so the pick can be undone. Building the strip from what is *left*
    after filtering is what made a clicked lane's own button disappear."""
    page = _client().get(PAGE).text
    assert "state.chosen" in page
    assert "state.hidden" not in page
    # the strip is built from everything the auxiliary switch admits, not from
    # what survives the lane filter
    assert "admitted().forEach(function (item) {" in page
    assert "clear filters" in page


def test_the_default_query_asks_for_temporal_datatypes() -> None:
    assert "xsd:date" in DEFAULT_TIMELINE_QUERY
    assert "xsd:gYear" in DEFAULT_TIMELINE_QUERY


def test_the_items_route_needs_a_token() -> None:
    assert _client().post(ITEMS, json={"uris": []}).status_code in (401, 403)


def test_the_items_route_returns_items_lanes_and_span() -> None:
    body = _client().post(
        ITEMS,
        json={"uris": []},
        headers={"Authorization": f"Bearer {TOKEN}"},
    )
    assert body.status_code == HTTPStatus.OK
    payload = body.json()
    assert set(payload) == {"items", "lanes", "swimlanes", "groupings", "span", "named"}


def _inline_script(page: str) -> str:
    return main_inline_script(page, "timeline")


def test_the_timeline_page_script_parses(tmp_path) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed; the syntax check needs a JS parser")
    script = tmp_path / "page.js"
    script.write_text(_inline_script(render_timeline_html(DEFAULT_TIMELINE_QUERY, ITEMS)))
    done = subprocess.run(  # noqa: S603
        [node, "--check", str(script)], capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, f"the timeline page's script does not parse:\n{done.stderr}"


def test_the_app_layer_script_parses(tmp_path) -> None:
    """The asset itself, so a broken edit fails before it reaches a page."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed; the syntax check needs a JS parser")
    from importlib.resources import files

    script = tmp_path / "app.js"
    script.write_text(
        (files("ster") / "viz_timeline" / "assets" / "timeline_app.js").read_text(encoding="utf-8")
    )
    done = subprocess.run(  # noqa: S603
        [node, "--check", str(script)], capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, f"timeline_app.js does not parse:\n{done.stderr}"


def _app_js() -> str:
    from importlib.resources import files

    return (files("ster") / "viz_timeline" / "assets" / "timeline_app.js").read_text(
        encoding="utf-8"
    )


def test_date_only_events_are_drawn_as_points_and_periods_as_boxes() -> None:
    """vis-timeline's own item types carry the distinction: a period is a
    `range` box, a single date a `point` — a dot at the date with its label
    starting there, where a `box` hung its connecting line from the middle."""
    js = _app_js()
    assert "type: i.end ? 'range' : 'point'" in js
    assert "'box'" not in js


def test_date_only_events_have_no_border_or_background() -> None:
    page = _client().get(PAGE).text
    # Declared after the instant/provenance colours so it wins on equal specificity.
    point_rule = ".vis-item.vis-point{background:transparent;border:none}"
    assert point_rule in page
    assert page.index(point_rule) > page.index(".vis-item.provenance{")


def test_the_dot_keeps_the_colour_of_its_kind() -> None:
    page = _client().get(PAGE).text
    assert ".vis-item.vis-dot.instant{" in page
    assert ".vis-item.vis-dot.provenance{" in page


def test_a_period_too_narrow_for_its_label_shows_it_beside_the_box() -> None:
    """The overflow is vis-timeline's own mode for text wider than its item, so
    stacking reserves the label's room; the margin moves it past the right edge."""
    page = _client().get(PAGE).text
    assert ".vis-item.vis-range.beside .vis-item-overflow{overflow:visible}" in page
    assert ".vis-item.vis-range.beside .vis-item-content{margin-left:100%}" in page


# ── after/before: rejected early, and never reflected unescaped ──────────────


def test_an_after_value_that_is_not_date_shaped_is_rejected() -> None:
    """Caught at the API boundary before it ever reaches the rendered page —
    the CodeQL/SonarQube-flagged sink this pair of tests exists to close."""
    response = _client().get(PAGE, params={"after": "</script><script>alert(1)</script>"})

    assert response.status_code == HTTPStatus.BAD_REQUEST


def test_a_valid_after_value_is_accepted_and_embedded() -> None:
    page = _client().get(PAGE, params={"after": "2025-01-01"}).text

    assert '"after": "2025-01-01"' in page


def test_a_valid_before_value_is_accepted_and_embedded() -> None:
    page = _client().get(PAGE, params={"before": "2025-01-01"}).text

    assert '"before": "2025-01-01"' in page


@pytest.mark.parametrize(
    "value",
    [
        "2025",
        "2025-06",
        "2025-06-01",
        "2025-06-01T10:00",
        "2025-06-01T10:00+01:00",
        "2025-06-01T10:00.5Z",
        "2025-06-01T10:00:00.5Z",
        "2025-06-01T10:00:00-01:00",
    ],
)
def test_every_shape_time_shapes_recognises_is_accepted(value: str) -> None:
    """One shape per xsd:gYear/gYearMonth/date/dateTime — see
    time_shapes.TEMPORAL_DATATYPES, which this validation exists to mirror."""
    assert _client().get(PAGE, params={"before": value}).status_code == HTTPStatus.OK


@pytest.mark.parametrize("value", ["not-a-date", "2025/06/01", "2025-1-1", "'; DROP--"])
def test_a_garbled_before_value_is_rejected(value: str) -> None:
    assert _client().get(PAGE, params={"before": value}).status_code == HTTPStatus.BAD_REQUEST


def test_render_timeline_html_never_lets_a_bound_break_out_of_its_script_tag() -> None:
    """The API's regex guard is one caller. This is the sink itself: even a
    value that guard would never let through must not be able to close the
    inline `<script>` tag it is embedded in, so a second caller with no such
    guard cannot reopen the same reflected-XSS hole."""
    hostile = '"; </script><script>alert(document.cookie)</script>'
    page = render_timeline_html(DEFAULT_TIMELINE_QUERY, ITEMS, after=hostile)

    assert "</script><script>alert" not in page
    assert "\\u003c/script\\u003e" in page


def test_narrow_periods_are_rechecked_after_every_zoom() -> None:
    js = _app_js()
    assert "state.timeline.off('rangechanged', placeLabels)" in js
    assert "state.timeline.on('rangechanged', placeLabels)" in js
    assert "state.beside[item.id] ? ' beside' : ''" in js
    # Only periods can be narrow: a single date is a point with a free label.
    assert "if (!i.end) return;" in js


# ---- embed mode: the page without its own chrome, for showing inside another page ----------------


def _hidden_by_embed(html: str) -> list[str] | None:
    marker = '<style id="ster-embed">'
    if marker not in html:
        return None
    return html.split(marker, 1)[1].split("{display:none !important}", 1)[0].split(",")


def test_timeline_page_without_embed_carries_no_embed_style() -> None:
    assert _hidden_by_embed(_client().get(PAGE).text) is None


def test_timeline_embed_hides_the_pages_own_chrome() -> None:
    hidden = _hidden_by_embed(_client().get(PAGE, params={"embed": "1"}).text)
    assert hidden is not None
    assert {"header", "#qbox"} <= set(hidden)


def test_timeline_embed_leaves_the_frieze_itself_alone() -> None:
    hidden = _hidden_by_embed(_client().get(PAGE, params={"embed": "1"}).text) or []
    assert "#tl" not in hidden
    assert "#main" not in hidden


def test_timeline_embed_keeps_query_token_and_date_range() -> None:
    params = {
        "q": DEFAULT_TIMELINE_QUERY,
        "embed": "1",
        "after": "2025-01-01",
        "before": "2026-01-01",
    }
    text = _client().get(PAGE, params=params).text
    assert TOKEN in text
    assert "2025-01-01" in text
    assert "2026-01-01" in text


def test_timeline_embed_style_sits_in_the_head() -> None:
    text = _client().get(PAGE, params={"embed": "1"}).text
    assert text.index('id="ster-embed"') < text.index("</head>")


@pytest.mark.parametrize(
    ("value", "embedded"), [("1", True), ("true", True), ("0", False), ("false", False)]
)
def test_timeline_embed_flag_values(value: str, embedded: bool) -> None:
    text = _client().get(PAGE, params={"embed": value}).text
    assert (_hidden_by_embed(text) is not None) is embedded


def test_timeline_embed_value_that_is_not_a_boolean_leaves_the_page_whole() -> None:
    response = _client().get(PAGE, params={"embed": "maybe"})

    assert response.status_code == HTTPStatus.OK
    assert _hidden_by_embed(response.text) is None


def test_timeline_embed_does_not_loosen_the_date_validation() -> None:
    assert (
        _client().get(PAGE, params={"embed": "1", "after": "<script>"}).status_code
        == HTTPStatus.BAD_REQUEST
    )


def test_the_timeline_renderer_takes_embed_directly() -> None:
    assert _hidden_by_embed(render_timeline_html("SELECT 1", ITEMS, embed=True)) is not None
    assert _hidden_by_embed(render_timeline_html("SELECT 1", ITEMS)) is None


# ── swimlanes: the items route groups by a link, the page folds the groups ─────

_ROADMAP_TTL = textwrap.dedent(
    """\
    @prefix ex: <https://example.org/rm#> .
    @prefix owl: <http://www.w3.org/2002/07/owl#> .
    @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
    @prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
    ex:Story a owl:Class ; rdfs:label "Story" .
    ex:Checkout rdfs:label "Checkout" . ex:Search rdfs:label "Search" .
    ex:s1 a ex:Story ; ex:product ex:Checkout ; ex:due "2026-03-01"^^xsd:date .
    ex:s2 a ex:Story ; ex:product ex:Checkout ; ex:due "2026-04-01"^^xsd:date .
    ex:s3 a ex:Story ; ex:product ex:Search ; ex:due "2026-05-01"^^xsd:date .
    """
)
_STORY_URIS = [f"https://example.org/rm#s{i}" for i in (1, 2, 3)]
_PRODUCT_LINK = "link:https://example.org/rm#product"


def _roadmap_client(tmp_path) -> TestClient:
    path = tmp_path / "roadmap.ttl"
    path.write_text(_ROADMAP_TTL, encoding="utf-8")
    app = create_app(
        store.load(path),
        TOKEN,
        SSEBroadcaster(),
        save_fn=lambda _t: None,
        viz_registry=build_registry(),
    )
    return TestClient(app)


def _timeline(client: TestClient, **extra):
    response = client.post(
        ITEMS,
        json={"uris": _STORY_URIS, **extra},
        headers={"Authorization": f"Bearer {TOKEN}"},
    )
    return response


def test_the_api_offers_the_links_the_stories_could_be_grouped_by(tmp_path) -> None:
    payload = _timeline(_roadmap_client(tmp_path)).json()

    offered = {g["by"]: g["kind"] for g in payload["groupings"]}
    assert offered[_PRODUCT_LINK] == "link"
    assert offered["when:quarter"] == "when"  # the stories span two quarters
    assert "when:year" not in offered  # ...but one year: that grain would be a single group
    assert payload["swimlanes"] == []  # nothing asked for, nothing grouped


def test_the_api_groups_the_stories_into_one_swimlane_per_product(tmp_path) -> None:
    payload = _timeline(_roadmap_client(tmp_path), group_by=_PRODUCT_LINK).json()

    assert [(s["label"], s["count"]) for s in payload["swimlanes"]] == [
        ("Checkout", 2),
        ("Search", 1),
    ]
    assert {i["swimlaneLabel"] for i in payload["items"]} == {"Checkout", "Search"}


@pytest.mark.parametrize(
    "bad", ["not a url", "javascript:alert(1)", "link:", "when:decade", "^http://x"]
)
def test_a_group_by_that_is_not_an_iri_is_refused(tmp_path, bad) -> None:
    assert (
        _timeline(_roadmap_client(tmp_path), group_by=bad).status_code
        == HTTPStatus.UNPROCESSABLE_ENTITY
    )


def test_the_page_offers_grouping_and_folding() -> None:
    page = render_timeline_html("SELECT 1", ITEMS)

    for control in ('id="group-by"', 'id="fold-all"', 'id="unfold-all"'):
        assert control in page


def test_the_page_script_nests_class_lanes_under_a_foldable_swimlane() -> None:
    page = render_timeline_html("SELECT 1", ITEMS)

    # ster's own layer, not the vendored library (which also knows these names): the
    # page must ask for the grouping and hand the library nested groups to fold.
    app_layer = page[page.index("__STER_TIMELINE__") :]
    for api in ("nestedGroups:", "showNested:", "group_by:"):
        assert api in app_layer


def test_the_lane_inside_a_swimlane_can_be_chosen_in_the_request(tmp_path) -> None:
    payload = _timeline(
        _roadmap_client(tmp_path), group_by=_PRODUCT_LINK, lane_by="when:quarter"
    ).json()

    assert {i["groupLabel"] for i in payload["items"]} == {"2026-Q1", "2026-Q2"}


def test_a_lane_by_that_is_not_a_dimension_is_refused(tmp_path) -> None:
    response = _timeline(_roadmap_client(tmp_path), lane_by="whatever")

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


# ── the page opens already grouped when its URL says so ───────────────────────


def _page_config(page: str) -> dict:
    import json

    marker = "window.__STER_TIMELINE__="
    start = page.index(marker) + len(marker)
    return json.loads(page[start : page.index(";</script>", start)])


def _page(**params) -> TestClient:
    return _client().get(PAGE, params={"q": "SELECT 1", **params})


def test_a_link_can_open_the_page_grouped_and_folded() -> None:
    page = _page(group="link:https://example.org/rm#product", lane="when:quarter", fold="all").text

    config = _page_config(page)
    assert config["group"] == "link:https://example.org/rm#product"
    assert config["lane"] == "when:quarter"
    assert config["fold"] == "all"


def test_a_page_with_no_grouping_params_opens_as_before() -> None:
    config = _page_config(_page().text)

    assert (config["group"], config["lane"], config["fold"]) == (None, None, None)


@pytest.mark.parametrize("name", ["group", "lane"])
@pytest.mark.parametrize("bad", ["</script><script>alert(1)</script>", "nonsense", "link:x y"])
def test_a_dimension_in_the_url_that_is_not_one_is_refused(name: str, bad: str) -> None:
    assert _page(**{name: bad}).status_code == HTTPStatus.BAD_REQUEST


@pytest.mark.parametrize("bad", ["a b", 'a"b', "a<b", "a'b", "x" * 2001])
def test_a_fold_list_that_could_break_out_of_the_script_is_refused(bad: str) -> None:
    assert _page(fold=bad).status_code == HTTPStatus.BAD_REQUEST


def test_a_fold_list_of_swimlane_keys_is_accepted() -> None:
    page = _page(fold="https://example.org/rm#Checkout,2026-Q2").text

    assert _page_config(page)["fold"] == "https://example.org/rm#Checkout,2026-Q2"


def test_the_page_can_pick_the_lanes_and_copy_its_own_link() -> None:
    page = render_timeline_html("SELECT 1", ITEMS)

    for control in ('id="lane-by"', 'id="copy-link"'):
        assert control in page


# ── the loading cover: something to look at while the data comes ──────────────


def test_the_cover_is_in_the_markup_so_it_shows_before_any_script_runs() -> None:
    page = render_timeline_html("SELECT 1", ITEMS)

    cover = page[page.index('<div id="loading"') : page.index('<div id="panel"')]
    assert "hidden" not in cover.split(">", 1)[0]  # visible from the first paint
    for part in ("loading-msg", "loading-bar", "loading-pct", 'class="spin"'):
        assert part in cover
    assert page.index('id="loading"') < page.index("<script")  # before the library and the app


def test_the_cover_sits_over_the_frieze_not_beside_it() -> None:
    page = render_timeline_html("SELECT 1", ITEMS)

    assert "#main{" in page and "position:relative" in page.split("#main{", 1)[1].split("}", 1)[0]
    assert "#loading{position:absolute;inset:0" in page


def test_the_cover_respects_reduced_motion() -> None:
    assert "prefers-reduced-motion" in render_timeline_html("SELECT 1", ITEMS)


def test_every_step_of_loading_reports_progress_and_every_exit_clears_the_cover() -> None:
    page = render_timeline_html("SELECT 1", ITEMS)
    app_layer = page[page.index("__STER_TIMELINE__") :]

    for step in ("Running the query", "looking up their moments", "Drawing "):
        assert step in app_layer
    # started in load() and reresolve(); cleared on success, on an empty result and on both errors
    assert app_layer.count("idle();") >= MIN_IDLE_CALLS
    assert "readJson(r, 5, 30)" in app_layer and "readJson(r, 40, 80)" in app_layer


def test_drawing_does_not_wait_on_an_animation_frame_a_background_tab_never_runs() -> None:
    """A link opened in a new background tab got stuck on its cover: no frame ever fired."""
    app_layer = render_timeline_html("SELECT 1", ITEMS)
    app_layer = app_layer[app_layer.index("__STER_TIMELINE__") :]
    paint = app_layer[app_layer.index("function paint()") :].split("\n  }\n", 1)[0]

    assert "requestAnimationFrame" in paint
    assert "setTimeout(go, 100)" in paint  # the timer that lets it through without a frame
