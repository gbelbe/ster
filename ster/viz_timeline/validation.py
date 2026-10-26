"""What a request may spell: the date bounds, the grouping dimension and the fold of a timeline.

Each check returns the value when it passes and raises :class:`~ster.viz_tool.ViewRefused` when it does not. Whatever passes
reaches the timeline page's inline script, so the accepted alphabet is part of what keeps it safe.
"""

from __future__ import annotations

import re
from typing import Final

from ..viz_tool import ViewRefused

# The shapes /timeline's after/before may take — a year, a year-month, a date,
# or a full date-time, matching exactly what time_shapes.TEMPORAL_DATATYPES
# recognises (xsd:gYear/gYearMonth/date/dateTime). Date-time suffixes are
# composed from flat parts rather than one expression with nested optionals.
_TIMELINE_DATE_TIME = r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}"
_TIMELINE_TIME_SUFFIXES = ("", r":\d{2}", r"\.\d{1,6}", r":\d{2}\.\d{1,6}")
_TIMELINE_TIMEZONES = ("", "Z", r"[+-]\d{2}:\d{2}")
_TIMELINE_BOUND_SHAPES: Final = (
    re.compile(r"\d{4}"),
    re.compile(r"\d{4}-\d{2}"),
    re.compile(r"\d{4}-\d{2}-\d{2}"),
    *(
        re.compile(_TIMELINE_DATE_TIME + time_suffix + timezone)
        for time_suffix in _TIMELINE_TIME_SUFFIXES
        for timezone in _TIMELINE_TIMEZONES
    ),
)


# Which swimlanes a link opens folded: `all`, `none`, or the swimlanes' own keys (an IRI, a bucket
# like 2026-Q2, a value) joined by commas. Whitespace and the characters that could close a tag
# or a string are refused; the sink escapes the rest.
_TIMELINE_FOLD: Final = re.compile(r"[^\s\"'<>\\]{1,2000}")


def validated_timeline_bound(value: str, field_name: str) -> str | None:
    """*value* if it has one of the shapes above, else a 400.

    The one thing this must never do is let *value* through unchanged when it
    doesn't: it reaches ``render_timeline_html``, which splices it into the
    timeline page's inline ``<script>`` tag — the sink CodeQL and SonarQube
    both flagged as a reflected XSS before this check existed. Restricting the
    accepted alphabet to digits, ``-``, ``:``, ``.``, ``T``, ``Z``, ``+`` makes
    ``</script>`` impossible to spell in a value that passes; that is a
    byproduct of validating *shape*, not a second escaping step — the escaping
    itself belongs to, and lives in, ``timeline_html._safe_json_for_script``,
    the actual sink, so this check is free to be about correctness rather than
    safety and still get safety for it.
    """
    if not value:
        return None
    if any(shape.fullmatch(value) for shape in _TIMELINE_BOUND_SHAPES):
        return value
    raise ViewRefused(
        status=400,
        detail=f"Invalid {field_name}: expected ISO-like date/datetime.",
    )


def validated_dimension(value: str | None, field_name: str, status: int = 400) -> str | None:
    """*value* if it spells a grouping dimension (see ``time_shapes.is_dimension``), else an error.

    Like the date bounds, it reaches the timeline page's inline ``<script>``, so what passes is a
    fixed vocabulary plus an IRI with no whitespace; ``</script>`` cannot be spelled in it.
    """
    from .time_shapes import is_dimension  # noqa: PLC0415

    if not value:
        return None
    if is_dimension(value):
        return value
    raise ViewRefused(
        status=status,
        detail=(
            f"Invalid {field_name}: expected class, none, when:year|quarter|month, "
            "or link:/inverse:/value: followed by a predicate IRI."
        ),
    )


def validated_fold(value: str) -> str | None:
    if not value:
        return None
    if _TIMELINE_FOLD.fullmatch(value):
        return value
    raise ViewRefused(
        status=400, detail="Invalid fold: expected all, none or a comma-separated list."
    )
