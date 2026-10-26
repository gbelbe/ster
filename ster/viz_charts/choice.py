"""Which charts fit a result, best first, each with the reason.

The rules were those of ``agent-app``'s ``viz.js`` ``candidates``, in the order they are tried:

    one row, a measure ........................ key figure
    a date column + a measure ................. line, or bars
    one category + one measure ................ bars; doughnut too when 2-6 positive parts
    one category + 2-4 measures ............... grouped bars, stacked bars
    two categories + one measure .............. grouped bars, stacked bars (the smaller one is the series)
    2+ measures, many rows .................... scatter

Anything else gets no chart: the table already shows it. Geography and time belong to the map and the timeline.

The reason is a catalog key and its parameters, not a sentence: the page that shows it translates it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Any, Final

from ..result_profile import ResultProfile

KPI: Final = "kpi"
LINE: Final = "line"
BAR: Final = "bar"
DONUT: Final = "donut"
GROUPED: Final = "grouped"
STACKED: Final = "stacked"
SCATTER: Final = "scatter"

_LINE_MIN_POINTS = 3  # two points make a step, not a trend
_BAR_MANY_ROWS = 20
_DONUT_ROWS = range(2, 7)
_MEASURES_PER_GROUP = range(2, 5)
_SERIES_MAX = 6
_AXIS_MAX = 30
_SCATTER_MIN_ROWS = 6
_SCATTER_MEASURES = 2  # one for each axis
_PIVOT_CATEGORIES = 2  # one for the series, one for the axis


@dataclass(frozen=True)
class Candidate:
    """A chart that fits: its *kind*, the catalog key of why (*why*) with its *params*, and whether it is the pick."""

    kind: str
    why: str
    params: Mapping[str, Any] = field(default_factory=dict)
    recommended: bool = False


def _one_row(profile: ResultProfile) -> list[Candidate]:
    count = len(profile.measures)
    why = (
        Candidate(KPI, "why.kpi_single")
        if count == 1
        else Candidate(KPI, "why.kpi_many", {"n": count})
    )
    return [replace(why, recommended=True)]


def _over_time(profile: ResultProfile) -> list[Candidate]:
    enough = profile.row_count >= _LINE_MIN_POINTS
    return [
        Candidate(LINE, "why.line", recommended=enough),
        Candidate(BAR, "why.bar_period", recommended=not enough),
    ]


def _one_category_one_measure(profile: ResultProfile) -> list[Candidate]:
    n = profile.row_count
    many = n > _BAR_MANY_ROWS
    found = [
        Candidate(BAR, "why.bar_many" if many else "why.bar_cats", {} if many else {"n": n}, True)
    ]
    figures = profile.measures[0].figures
    if n in _DONUT_ROWS and figures is not None and figures.can_be_parts:
        found.append(Candidate(DONUT, "why.donut", {"n": n}))
    return found


def _one_category_several_measures(profile: ResultProfile) -> list[Candidate]:
    return [
        Candidate(GROUPED, "why.grouped_measures", {"n": len(profile.measures)}, True),
        Candidate(STACKED, "why.stacked_sum"),
    ]


def _two_categories(profile: ResultProfile) -> list[Candidate]:
    series, axis = sorted(profile.categories, key=lambda c: c.distinct)
    if series.distinct > _SERIES_MAX or axis.distinct > _AXIS_MAX:
        return []
    params = {"series": series.name, "x": axis.name}
    return [
        Candidate(GROUPED, "why.grouped_series", params, True),
        Candidate(STACKED, "why.stacked_series", params),
    ]


def _first_rule(profile: ResultProfile) -> list[Candidate]:
    measures, categories, dates = profile.measures, profile.categories, profile.dates
    if measures and profile.row_count == 1 and not dates:
        return _one_row(profile)
    if dates and measures:
        return _over_time(profile)
    if len(categories) == 1 and len(measures) == 1:
        return _one_category_one_measure(profile)
    if len(categories) == 1 and len(measures) in _MEASURES_PER_GROUP:
        return _one_category_several_measures(profile)
    if len(categories) == _PIVOT_CATEGORIES and len(measures) == 1:
        return _two_categories(profile)
    return []


def _scatter(profile: ResultProfile) -> Candidate:
    first, second = profile.measures[:2]
    return Candidate(
        SCATTER, "why.scatter", {"a": first.name, "b": second.name}, not profile.categories
    )


def candidates(profile: ResultProfile) -> list[Candidate]:
    """The charts that fit *profile*, best first; exactly one is recommended unless none fits."""
    if not profile.row_count:
        return []
    found = _first_rule(profile)
    wants_scatter = (
        len(profile.measures) >= _SCATTER_MEASURES
        and profile.row_count >= _SCATTER_MIN_ROWS
        and not profile.dates
    )
    if wants_scatter and not any(c.kind == SCATTER for c in found):
        found.append(_scatter(profile))
    if found and not any(c.recommended for c in found):
        found[0] = replace(found[0], recommended=True)
    return found
