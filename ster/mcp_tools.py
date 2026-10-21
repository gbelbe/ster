"""What the MCP server offers: the declaration of each tool, as the client reads it in ``tools/list``.

Pure data and one small builder, apart from the wire layer (:mod:`ster.mcp_server`) that routes a
call to its handler. The names of the arguments live here too, written once, because the handlers
read them back by the same spelling.
"""

from __future__ import annotations

from typing import Any, Final

from . import agent_view
from .view_links import VIEWS

_STRING = {"type": "string"}
ARG_QUERY: Final = "query"
ARG_RUN_ID: Final = "run_id"
ARG_QUESTION: Final = "question"
QUESTION_MAX: Final = 10000  # characters of a step question, from _meta or from the argument
_VIEW_ENUM: Final = {**_STRING, "enum": list(VIEWS)}
_INTEGER: Final = "integer"  # JSON-Schema type and bound names, written once
_MINIMUM: Final = "minimum"
ARG_LIMIT: Final = "limit"
ARG_OFFSET: Final = "offset"
ARG_PREDICATES: Final = "predicates"
ARG_TYPES: Final = "types"
_LIMIT_SCHEMA = {"type": _INTEGER, _MINIMUM: 1, "maximum": 200}

# The key every tool and every parameter carries. Named once so the ratchet
# counts one spelling, and so the schema shape stays greppable.
_DESC: Final = "description"

# Shared by every tool that can bound a timeline: keeps only the *moments* that
# fall on or after/before these, not the entities a query or a URI names — an
# entity dated both in 1977 and in 2026 is still named either way, but only one
# of its two moments belongs on a timeline asked for "after 2025". Any
# xsd:date/dateTime/gYear form works ("2025", "2025-06", "2025-06-01T10:00:00");
# looser precision on one side of the comparison is fine.
ARG_AFTER: Final = "after"
ARG_BEFORE: Final = "before"
_DATE_RANGE_ARGS: Final[dict[str, Any]] = {
    ARG_AFTER: {
        **_STRING,
        _DESC: (
            "Timeline: keep only moments on or after this date/dateTime/year (e.g. '2025-01-01'). "
            "Filters moments, not which entities are considered."
        ),
    },
    ARG_BEFORE: {**_STRING, _DESC: "Timeline: keep only moments on or before this date."},
}


# How the timeline opens, for the two tools that return a link to it. `group` is a *dimension*:
# a way of sorting the entities into foldable swimlanes. The result of a first call lists, in
# `view_groupings`, the ones that exist for its entities, so a second call picks from those
# instead of guessing at predicates.
ARG_GROUP = "group"
ARG_LANE = "lane"
ARG_FOLD = "fold"
_TIMELINE_LOOK_ARGS: Final[dict[str, Any]] = {
    ARG_GROUP: {
        **_STRING,
        _DESC: (
            "Timeline: swimlanes. 'class', 'when:year'|'when:quarter'|'when:month', or "
            "'link:'|'inverse:'|'value:' followed by a predicate IRI. The result's 'view_groupings' "
            "lists those that exist for these entities: read it, then pass one back."
        ),
    },
    ARG_LANE: {
        **_STRING,
        _DESC: "Timeline: lanes inside each swimlane, as 'group'. Default 'class'; 'none' for one row.",
    },
    ARG_FOLD: {
        **_STRING,
        _DESC: "Timeline: swimlanes that open folded: 'all', or their keys separated by commas.",
    },
}


# run_sparql takes the same timeline parameters as open_view, which documents them: repeating five long
# descriptions in the list of tools every model reads at the start of a session costs more than it explains.
_TIMELINE_ARGS_SEE_OPEN_VIEW: Final[dict[str, Any]] = {
    **{
        name: {**_STRING, _DESC: "Timeline view only: as for open_view."}
        for name in (ARG_AFTER, ARG_BEFORE, ARG_LANE, ARG_FOLD)
    },
    ARG_GROUP: {
        **_STRING,
        _DESC: "Timeline view only, as for open_view: the result's 'view_groupings' lists the options.",
    },
}


def _tool(
    name: str,
    description: str,
    properties: dict[str, Any] | None = None,
    required: list[str] | None = None,
) -> dict[str, Any]:
    """Build one MCP tool declaration without repeating JSON-Schema scaffolding."""
    schema: dict[str, Any] = {
        "type": "object",
        "properties": properties or {},
        "additionalProperties": False,
    }
    if required:
        schema["required"] = required
    return {"name": name, "description": description, "inputSchema": schema}


TOOLS: list[dict[str, Any]] = [
    _tool(
        "get_overview",
        (
            "Orientation for the whole ontology/taxonomy: its URI and title, the number of "
            "schemes, concepts, classes, individuals and properties, the concept schemes, "
            "and every language present on labels."
        ),
        {"lang": _STRING},
    ),
    _tool(
        "get_entity",
        (
            "Full detail for one entity by URI: kind (concept/class/individual/property/"
            "scheme), labels, descriptions, parent and child entities, and rdf:types. "
            "Works for both SKOS concepts (broader/narrower) and OWL classes (subClassOf)."
        ),
        {"uri": _STRING, "lang": _STRING},
        ["uri"],
    ),
    _tool(
        "search_entities",
        (
            "Find entities whose label or URI contains the query (case-insensitive), across "
            "concepts, classes, individuals, properties and schemes. Use this to resolve a "
            "name the user mentions into a URI before calling get_entity."
        ),
        {ARG_QUERY: _STRING, ARG_LIMIT: _LIMIT_SCHEMA, "lang": _STRING},
        [ARG_QUERY],
    ),
    _tool(
        "get_vocabulary",
        (
            "The predicates, types, prefixes and language tags this file uses. Call it before writing "
            "SPARQL: it shows whether labels are on skos:prefLabel or rdfs:label, whether the "
            "hierarchy is skos:broader or rdfs:subClassOf, and which languages exist. Terms are "
            "names, most relevant first, already as a query writes them. Only the 30 first "
            "predicates and 15 types are listed: 'predicates_more' and 'types_more' say how "
            "many were left out, and the 'predicates' and 'types' arguments ask for more."
        ),
        {
            ARG_PREDICATES: {"type": _INTEGER, _MINIMUM: 0},
            ARG_TYPES: {"type": _INTEGER, _MINIMUM: 0},
        },
    ),
    _tool(
        "get_timeline",
        (
            "Everything the file dates, as instants and intervals ready to plot, plus the "
            "URL of ster's timeline page. Pass a URI to narrow it to the dated entities "
            "that point to it, or 'after'/'before' to keep only moments in a date range."
        ),
        {"uri": _STRING, ARG_LIMIT: _LIMIT_SCHEMA, **_DATE_RANGE_ARGS},
    ),
    _tool(
        "run_sparql",
        (
            "Run a read-only SPARQL query (SELECT or ASK) against the open file; update forms are "
            "refused. Call get_vocabulary first and build the query from the predicates it reports. "
            "At most 'limit' rows come back (default 25): 'row_count' is the full count and "
            "'truncated' says rows were cut, then read on with 'offset' set to 'next_offset', or "
            "better aggregate (COUNT, GROUP BY), filter or add a LIMIT. URIs of known namespaces "
            "come as prefixed names, with the 'prefixes' used. A query is stopped after 10 seconds "
            "('timeout'). On zero rows, 'unknown_terms' names what the graph has never heard of, "
            "with a 'did_you_mean'. Do not name a variable after a write keyword (?add, ?copy, "
            "?create, ?move): the read-only guard refuses it."
        ),
        {
            ARG_QUERY: _STRING,
            ARG_QUESTION: {
                "type": "string",
                "maxLength": QUESTION_MAX,
                _DESC: (
                    "One plain sentence: what this query looks for, in the user's language (e.g. "
                    "'Count the open epics of the CCDP'). It titles the step in the trace: give it "
                    "on every call."
                ),
            },
            "view": {
                **_VIEW_ENUM,
                _DESC: (
                    "Also show the result in ster's 'map' (rows with coordinates, or naming an "
                    "entity that has them), 'timeline' (dated entities) or 'graph' (needs a CONSTRUCT "
                    "or DESCRIBE). Opens by itself when ster runs on the caller's machine ('opened' "
                    "says whether it did); otherwise hand 'view_url' to the user. If it cannot be "
                    "built, 'view_unavailable' says why."
                ),
            },
            "open": {
                "type": "boolean",
                _DESC: "false to get the link without opening a browser (default true).",
            },
            ARG_LIMIT: {
                "type": _INTEGER,
                _MINIMUM: 1,
                "maximum": agent_view.AGENT_ROW_LIMIT_MAX,
                _DESC: (
                    f"Most rows to return (default {agent_view.AGENT_ROW_LIMIT}, at most "
                    f"{agent_view.AGENT_ROW_LIMIT_MAX})."
                ),
            },
            ARG_OFFSET: {
                "type": _INTEGER,
                _MINIMUM: 0,
                _DESC: "Rows to skip: the 'next_offset' of a cut answer reads the next page.",
            },
            **_TIMELINE_ARGS_SEE_OPEN_VIEW,
        },
        [ARG_QUERY],
    ),
    _tool(
        "open_view",
        (
            "Show a SPARQL query's result to the user in one of ster's views: 'map' (places), "
            "'timeline' (dated things) or 'graph' (the triples of a CONSTRUCT or DESCRIBE). Opens "
            "the page when you run on the same machine as ster, otherwise returns the link. Opens "
            "nothing for an empty view ('view_unavailable' says why). Build the query as for "
            "run_sparql. For a timeline bound dates with 'after'/'before': a FILTER on the query's "
            "own date variable picks entities, not which of their moments are drawn."
        ),
        {
            "view": _VIEW_ENUM,
            ARG_QUERY: _STRING,
            "open": {
                "type": "boolean",
                _DESC: "false to get the link without opening a browser (default true).",
            },
            **_DATE_RANGE_ARGS,
            **_TIMELINE_LOOK_ARGS,
        },
        ["view", ARG_QUERY],
    ),
    _tool(
        "get_query_trace",
        (
            "Inspect a recorded query trace by run ID. Returns the natural-language question, "
            "status, event count, and logical steps. Query tracing must be enabled."
        ),
        {ARG_RUN_ID: _STRING},
        [ARG_RUN_ID],
    ),
    _tool(
        "export_query_trace",
        (
            "Export a recorded query trace as PROV-O TriG text. Use the returned graph to "
            "visualise the query process or connect it to the domain graph."
        ),
        {ARG_RUN_ID: _STRING},
        [ARG_RUN_ID],
    ),
]
