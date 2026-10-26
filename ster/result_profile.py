"""What kind of data a query result holds: the one copy of those rules.

A viz tool decides whether it can draw a result from its shape: are there measures to plot,
dates to put on an axis, coordinates, entities, triples? This module answers that once, from
the columns and the cells alone, so a tool never re-implements it and the answer is the same
in every adapter.

Pure: it imports nothing from ster and touches no graph. What needs the graph (does this IRI
carry a geometry? a date?) is a question for the tool, asked after this profile says that
there are IRIs worth asking about.

The rules are those of ``agent-app``'s ``viz.js`` ``profile``, which this replaces in phase 4
of the decoupling plan, so the chart choices do not change.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Final

EMPTY: Final = "empty"
LATITUDE: Final = "lat"
LONGITUDE: Final = "lon"
TIME: Final = "time"
MEASURE: Final = "num"
CATEGORY: Final = "cat"

SELECT: Final = "SELECT"
GRAPH_QUERY_TYPES: Final = frozenset({"CONSTRUCT", "DESCRIBE"})

_NUMBER = re.compile(r"-?\d+(\.\d+)?")
_LEADING_ZERO = re.compile(r"-?0\d")  # 007 names something, it does not count
_ISO = re.compile(r"\d{4}(-\d{2}(-\d{2})?)?(T.*)?")
_ISO_MONTH = re.compile(r"\d{4}-\d{2}")
# Digits that name (a postcode, an id) rather than count.
_CODEISH = re.compile(r"(postal|postcode|zip|code|phone|siret|siren|ean|(^|_)id$|uri|iri)", re.I)
_TIMEISH = re.compile(
    r"(year|annee|année|date|month|mois|time|jour|day|week|semaine|quarter|trimestre)", re.I
)
_LATITUDE = re.compile(r"(lat|latitude)", re.I)
_LONGITUDE = re.compile(r"(lon|lng|long|longitude)", re.I)
_IRI = re.compile(r"https?://")


def _is_number(cell: str) -> bool:
    text = cell.strip()
    return bool(_NUMBER.fullmatch(text)) and not _LEADING_ZERO.match(text)


def _is_iso(cell: str) -> bool:
    return bool(_ISO.fullmatch(cell))


def _is_iri(cell: str) -> bool:
    return bool(_IRI.match(cell))


@dataclass(frozen=True)
class Figures:
    """The smallest and the sum of a measure: what a chart needs to know whether its values are parts of a whole."""

    minimum: float  # noqa: V107  # read by the charts tool
    total: float  # noqa: V107  # read by the charts tool

    @property
    def can_be_parts(self) -> bool:
        """Non-negative and adding up to something: the parts of a doughnut."""
        return self.minimum >= 0 and self.total > 0


@dataclass(frozen=True)
class ColumnProfile:
    """One column: its kind, how many distinct values it holds, and whether they are IRIs.

    A measure also carries its *figures*.
    """

    name: str
    index: int
    kind: str
    distinct: int
    iri: bool
    hidden: bool = False
    figures: Figures | None = None


def _kind_of(name: str, values: list[str]) -> str:
    if not values:
        return EMPTY
    numbers = all(_is_number(v) for v in values)
    if numbers and _LATITUDE.fullmatch(name):
        return LATITUDE
    if numbers and _LONGITUDE.fullmatch(name):
        return LONGITUDE
    if all(_is_iso(v) for v in values) and (
        _TIMEISH.search(name) or any(_ISO_MONTH.match(v) for v in values)
    ):
        return TIME
    if numbers and not _CODEISH.search(name):
        return MEASURE
    return CATEGORY


def _column(name: str, index: int, rows: Sequence[Sequence[str]]) -> ColumnProfile:
    values = [str(row[index]) for row in rows if index < len(row) and row[index] not in ("", None)]
    kind = _kind_of(name, values)
    numbers = [float(v) for v in values] if kind == MEASURE else []
    return ColumnProfile(
        name=name,
        index=index,
        kind=kind,
        distinct=len(set(values)),
        iri=bool(values) and all(_is_iri(v) for v in values),
        figures=Figures(min(numbers), sum(numbers)) if numbers else None,
    )


def _hide_echoed_ids(columns: list[ColumnProfile]) -> list[ColumnProfile]:
    """An IRI column that only repeats a label column is an id, not something to plot.

    The label is whichever plain-text category column pairs one to one with it, whatever it
    is called.
    """
    labels = {c.distinct for c in columns if c.kind == CATEGORY and not c.iri}
    return [
        replace(c, hidden=True) if c.iri and c.distinct > 1 and c.distinct in labels else c
        for c in columns
    ]


@dataclass(frozen=True)
class ResultProfile:
    """The shape of a query result, as far as the cells show it."""

    columns: tuple[ColumnProfile, ...]
    row_count: int
    query_type: str = SELECT

    def _visible(self, kind: str) -> tuple[ColumnProfile, ...]:
        return tuple(c for c in self.columns if c.kind == kind and not c.hidden)

    @property
    def measures(self) -> tuple[ColumnProfile, ...]:
        return self._visible(MEASURE)

    @property
    def categories(self) -> tuple[ColumnProfile, ...]:
        return self._visible(CATEGORY)

    @property
    def dates(self) -> tuple[ColumnProfile, ...]:
        return self._visible(TIME)

    @property
    def latitude(self) -> ColumnProfile | None:
        return next(iter(self._visible(LATITUDE)), None)

    @property
    def longitude(self) -> ColumnProfile | None:
        return next(iter(self._visible(LONGITUDE)), None)

    @property
    def iri_columns(self) -> tuple[ColumnProfile, ...]:
        """Columns of entities, the ones a tool may look up in the graph (hidden ids included)."""
        return tuple(c for c in self.columns if c.iri)

    @property
    def has_coordinates(self) -> bool:
        return self.latitude is not None and self.longitude is not None

    @property
    def is_graph_shaped(self) -> bool:
        """Triples, not rows: a CONSTRUCT or DESCRIBE that returned something."""
        return self.query_type in GRAPH_QUERY_TYPES and self.row_count > 0

    @property
    def is_aggregate(self) -> bool:
        """Groups with figures: a SELECT with a measure, where each other column names a group.

        The rows are summaries (a count per category, a total per month) rather than the
        things themselves, which is what a chart shows and a map or a graph does not.
        """
        if self.query_type != SELECT or not self.row_count or not self.measures:
            return False
        grouping = {CATEGORY, TIME}
        return all(c.kind in grouping or c.kind == MEASURE or c.hidden for c in self.columns)


def profile_of(
    columns: Sequence[str], rows: Sequence[Sequence[str]], query_type: str = SELECT
) -> ResultProfile:
    """Profile the columns and rows of a result (``QueryResult.columns`` / ``.rows``)."""
    profiled = [_column(name, index, rows) for index, name in enumerate(columns)]
    return ResultProfile(tuple(_hide_echoed_ids(profiled)), len(rows), query_type)
