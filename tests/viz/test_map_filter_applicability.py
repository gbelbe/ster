"""A facet row only judges the kinds of place that carry it.

Choosing "limited coverage" in a row that only coverage zones belong to used to
hide every antenna on the map, because an antenna has no coverage level and so
failed the row. A zone and the antennas around it could never be seen together.

The rule under test: a facet constrains a place only if some place of the same
kind carries that facet. Inside such a kind a place with no value is still
hidden — an unknown value is not a match.

The span between `@filters-begin` and `@filters-end` in the page script is run in
node, so this checks behaviour rather than the presence of a substring. Skipped
where node is absent, like the page's other script checks.
"""

from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from ster.viz_map import geo_map_html

S_BOUYGUES = "s_bouygues"
SUPPORT = "Support"
S_UNKNOWN = "s_unknown"
Z_BOUYGUES_LIMITED = "z_bouygues_limited"
PARCEL = "parcel"
TOWN_O = "town_o"
BOUYGUES = "bouygues"
ORANGE = "orange"
LIMITED = "limited"

_BEGIN = "@filters-begin"
_END = "/* @filters-end */"


def _span() -> str:
    page = geo_map_html._PAGE
    assert page.count(_BEGIN) == 1, "the filter span marker moved or was duplicated"
    assert page.count(_END) == 1, "the filter span end marker moved or was duplicated"
    return page.split(_BEGIN, 1)[1].split(_END, 1)[0].split("*/", 1)[1]


def _passing(points: list[dict], chosen: dict[str, list[str]]) -> set[str]:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed; the filter span needs a JS engine")
    program = f"""
const points = {json.dumps(points)};
const chosen = new Map(Object.entries({json.dumps(chosen)}).map(([k, v]) => [k, new Set(v)]));
function indexGeography() {{}}
{_span()}
indexFacets();
console.log(JSON.stringify(points.filter(passesFilters).map(p => p.uri)));
"""
    done = subprocess.run(  # noqa: S603
        [node, "-e", program], capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr
    return set(json.loads(done.stdout))


def _place(uri: str, kind: str, facets: dict[str, list[str]], ancestors: list[str] | None = None):
    return {"uri": uri, "kind": kind, "facets": facets, "ancestors": ancestors or []}


# Antennas carry an operator and a generation; coverage zones carry an operator and
# a level; the parcel carries none of them.
_WORLD = [
    _place(S_BOUYGUES, SUPPORT, {"Op": [BOUYGUES], "Gen": ["4g"]}),
    _place("s_orange", SUPPORT, {"Op": [ORANGE], "Gen": ["4g"]}),
    _place(S_UNKNOWN, SUPPORT, {"Gen": ["4g"]}),
    _place(Z_BOUYGUES_LIMITED, "Zone", {"Op": [BOUYGUES], "Niv": [LIMITED]}),
    _place("z_bouygues_good", "Zone", {"Op": [BOUYGUES], "Niv": ["good"]}),
    _place("z_orange_limited", "Zone", {"Op": [ORANGE], "Niv": [LIMITED]}),
    _place(PARCEL, "Parcel", {}),
]


def test_nothing_chosen_shows_everything() -> None:
    assert _passing(_WORLD, {}) == {p["uri"] for p in _WORLD}


def test_a_row_for_zones_leaves_antennas_alone() -> None:
    """The reported case: choosing a coverage level must not hide the antennas."""
    shown = _passing(_WORLD, {"Niv": [LIMITED]})

    assert {S_BOUYGUES, "s_orange", S_UNKNOWN, PARCEL} <= shown
    assert {Z_BOUYGUES_LIMITED, "z_orange_limited"} <= shown
    assert "z_bouygues_good" not in shown


def test_operator_and_level_together_show_antennas_and_the_matching_zone() -> None:
    shown = _passing(_WORLD, {"Op": [BOUYGUES], "Niv": [LIMITED]})

    assert shown == {S_BOUYGUES, Z_BOUYGUES_LIMITED, PARCEL}


def test_a_missing_value_is_unknown_not_a_match() -> None:
    """The antenna with no operator is of a kind that carries operators."""
    assert S_UNKNOWN not in _passing(_WORLD, {"Op": [ORANGE]})


def test_a_container_is_judged_on_what_lies_beneath_it() -> None:
    world = [
        _place("town_b", "Commune", {}),
        _place(TOWN_O, "Commune", {}),
        _place("a1", SUPPORT, {"Op": [BOUYGUES]}, ["town_b"]),
        _place("a2", SUPPORT, {"Op": [ORANGE]}, [TOWN_O]),
    ]

    shown = _passing(world, {"Op": [ORANGE]})

    assert shown == {TOWN_O, "a2"}
