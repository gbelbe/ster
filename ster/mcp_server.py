"""MCP (Model Context Protocol) wire layer for ster — read-only.

Speaks JSON-RPC 2.0. This module is deliberately **transport-free and
framework-free**: it turns one decoded JSON-RPC message into one reply dict (or
None for a notification), and nothing else. ``ster/api.py`` owns the HTTP route
that feeds it, because the ``fastapi only via ster.api`` import contract keeps
FastAPI out of every other module.

Only the handful of methods a read-only tools server needs are implemented —
``initialize``, ``tools/list``, ``tools/call`` — so this is a small, swappable
adapter: replacing it with the official ``mcp`` SDK should touch this file and
the route in ``api.py``, nothing else.

The tools themselves live in :mod:`ster.mcp_context`; this file only maps names
to arguments and shapes the reply.
"""

from __future__ import annotations

import json
import re
import threading
from collections import OrderedDict
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Any, Final

from . import agent_view, schema_check, warmup
from . import mcp_context as ctx
from .graph_source import source_of
from .mcp_views import INLINE_HINT, ApiPost, open_view
from .model import Taxonomy
from .query_shaping import declare_prefixes
from .query_trace import Event, get_recorder
from .query_trace.agent import agent_of
from .sparql_run import exception_details
from .view_links import VIEWS

SERVER_NAME = "ster"

# Hosts allowed to originate a browser request to the MCP endpoint. The MCP spec
# requires servers to validate Origin to prevent DNS rebinding: without it, a
# page the user visits could script requests against their local ster server and
# read the ontology. A non-browser client (agent CLI, curl) sends no Origin at
# all, which stays allowed — the header is only a defence against browsers.
_ALLOWED_ORIGIN_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", ""})


def origin_allowed(origin: str | None) -> bool:  # noqa: V103  # ster.api imports it by name
    """True when *origin* may talk to the MCP endpoint."""
    if not origin:
        return True  # no Origin: not a browser-initiated request
    if origin == "null":
        return False  # sandboxed iframe / file:// document
    from urllib.parse import urlparse  # noqa: PLC0415

    try:
        host = urlparse(origin).hostname
    except ValueError:
        return False
    return (host or "") in _ALLOWED_ORIGIN_HOSTS


# Protocol versions we answer to. Version negotiation (MCP lifecycle): echo the
# client's version when we support it, otherwise reply with ours and let the
# client decide whether to proceed. Echoing *any* string would be wrong — it
# would claim support for a dialect we have never implemented.
DEFAULT_PROTOCOL_VERSION = "2025-06-18"
SUPPORTED_PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")


def negotiate_version(requested: Any) -> str:
    """The protocol version to report back for *requested*."""
    if isinstance(requested, str) and requested in SUPPORTED_PROTOCOL_VERSIONS:
        return requested
    return DEFAULT_PROTOCOL_VERSION


# JSON-RPC 2.0 error codes (see the spec's reserved range).
PARSE_ERROR = -32700  # noqa: V107  # the spec's code, kept with the ones this file does use
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602

_STRING = {"type": "string"}
_ARG_QUERY: Final = "query"
_ARG_QUESTION: Final = "question"
_QUESTION_MAX: Final = 10000  # characters of a step question, from _meta or from the argument
_VIEW_ENUM: Final = {**_STRING, "enum": list(VIEWS)}
_INTEGER: Final = "integer"  # JSON-Schema type and bound names, written once
_MINIMUM: Final = "minimum"
_MESSAGE: Final = "message"  # the key a failure carries its explanation under
_ARG_LIMIT: Final = "limit"
_ARG_OFFSET: Final = "offset"
_ARG_PREDICATES: Final = "predicates"
_PREFIXES: Final = "prefixes"  # the key an answer carries its table of prefixes under
_ARG_TYPES: Final = "types"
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
_ARG_AFTER: Final = "after"
_ARG_BEFORE: Final = "before"
_DATE_RANGE_ARGS: Final[dict[str, Any]] = {
    _ARG_AFTER: {
        **_STRING,
        _DESC: (
            "Timeline: keep only moments on or after this date/dateTime/year (e.g. '2025-01-01'). "
            "Filters moments, not which entities are considered."
        ),
    },
    _ARG_BEFORE: {**_STRING, _DESC: "Timeline: keep only moments on or before this date."},
}


# How the timeline opens, for the two tools that return a link to it. `group` is a *dimension*:
# a way of sorting the entities into foldable swimlanes. The result of a first call lists, in
# `view_groupings`, the ones that exist for its entities, so a second call picks from those
# instead of guessing at predicates.
_ARG_GROUP = "group"
_ARG_LANE = "lane"
_ARG_FOLD = "fold"
_TIMELINE_LOOK_ARGS: Final[dict[str, Any]] = {
    _ARG_GROUP: {
        **_STRING,
        _DESC: (
            "Timeline: swimlanes. 'class', 'when:year'|'when:quarter'|'when:month', or "
            "'link:'|'inverse:'|'value:' followed by a predicate IRI. The result's 'view_groupings' "
            "lists those that exist for these entities: read it, then pass one back."
        ),
    },
    _ARG_LANE: {
        **_STRING,
        _DESC: "Timeline: lanes inside each swimlane, as 'group'. Default 'class'; 'none' for one row.",
    },
    _ARG_FOLD: {
        **_STRING,
        _DESC: "Timeline: swimlanes that open folded: 'all', or their keys separated by commas.",
    },
}


# run_sparql takes the same timeline parameters as open_view, which documents them: repeating five long
# descriptions in the list of tools every model reads at the start of a session costs more than it explains.
_TIMELINE_ARGS_SEE_OPEN_VIEW: Final[dict[str, Any]] = {
    **{
        name: {**_STRING, _DESC: "Timeline view only: as for open_view."}
        for name in (_ARG_AFTER, _ARG_BEFORE, _ARG_LANE, _ARG_FOLD)
    },
    _ARG_GROUP: {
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
        {_ARG_QUERY: _STRING, _ARG_LIMIT: _LIMIT_SCHEMA, "lang": _STRING},
        [_ARG_QUERY],
    ),
    _tool(
        "get_vocabulary",
        (
            "The predicates, types, prefixes and language tags this file uses. Call it before writing "
            "SPARQL: it shows whether labels are on skos:prefLabel or rdfs:label, whether the "
            "hierarchy is skos:broader or rdfs:subClassOf, and which languages exist. Terms are "
            "[name, count] pairs, most used first, already as a query writes them. Only the 30 most "
            "used predicates and 15 types are listed: 'predicates_more' and 'types_more' say how "
            "many were left out, and the 'predicates' and 'types' arguments ask for more."
        ),
        {
            _ARG_PREDICATES: {"type": _INTEGER, _MINIMUM: 0},
            _ARG_TYPES: {"type": _INTEGER, _MINIMUM: 0},
        },
    ),
    _tool(
        "get_timeline",
        (
            "Everything the file dates, as instants and intervals ready to plot, plus the "
            "URL of ster's timeline page. Pass a URI to narrow it to the dated entities "
            "that point to it, or 'after'/'before' to keep only moments in a date range."
        ),
        {"uri": _STRING, _ARG_LIMIT: _LIMIT_SCHEMA, **_DATE_RANGE_ARGS},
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
            _ARG_QUERY: _STRING,
            _ARG_QUESTION: {
                "type": "string",
                "maxLength": _QUESTION_MAX,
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
            _ARG_LIMIT: {
                "type": _INTEGER,
                _MINIMUM: 1,
                "maximum": agent_view.AGENT_ROW_LIMIT_MAX,
                _DESC: (
                    f"Most rows to return (default {agent_view.AGENT_ROW_LIMIT}, at most "
                    f"{agent_view.AGENT_ROW_LIMIT_MAX})."
                ),
            },
            _ARG_OFFSET: {
                "type": _INTEGER,
                _MINIMUM: 0,
                _DESC: "Rows to skip: the 'next_offset' of a cut answer reads the next page.",
            },
            **_TIMELINE_ARGS_SEE_OPEN_VIEW,
        },
        [_ARG_QUERY],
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
            _ARG_QUERY: _STRING,
            "open": {
                "type": "boolean",
                _DESC: "false to get the link without opening a browser (default true).",
            },
            **_DATE_RANGE_ARGS,
            **_TIMELINE_LOOK_ARGS,
        },
        ["view", _ARG_QUERY],
    ),
    _tool(
        "get_query_trace",
        (
            "Inspect a recorded query trace by run ID. Returns the natural-language question, "
            "status, event count, and logical steps. Query tracing must be enabled."
        ),
        {"run_id": _STRING},
        ["run_id"],
    ),
    _tool(
        "export_query_trace",
        (
            "Export a recorded query trace as PROV-O TriG text. Use the returned graph to "
            "visualise the query process or connect it to the domain graph."
        ),
        {"run_id": _STRING},
        ["run_id"],
    ),
]


_ERROR: Final = "error"  # the key a failed tool's answer carries its error code under
UNTRACED_META: Final = (
    "com.adeo/untraced"  # _meta key of a call that is only a health check: it leaves no trace
)
_SESSION_ID_MAX: Final = 256  # characters of the agent session id a call may carry
# What a tool call is about, for the callers that cannot say it: only run_sparql has an argument for it, and most
# clients cannot set _meta. The step title in the trace is then this, rather than a request the caller cannot meet.
_STEP_QUESTIONS: Final = {
    "get_overview": "Look at what the graph contains",
    "get_vocabulary": "List the vocabulary the graph uses",
    "get_entity": "Read one entity",
    "search_entities": "Search the graph for a name",
    "get_timeline": "Read a timeline",
}


@dataclass(frozen=True)
class CallContext:  # pylint: disable=too-many-instance-attributes  # what one MCP call knows about its caller
    """What one MCP call knows beyond its arguments.

    *base_url* is the server address the request arrived on — the only address
    a link handed back to the caller is sure to reach, since ``ster serve --port``
    never reaches the saved config. None when the call did not come over HTTP
    (tests, TUI).
    """

    base_url: str | None = None
    # ster's own HTTP API, for tools that must go through it (open_view), and
    # a browser opener — set only when the caller is on this machine.
    api_post: ApiPost | None = None
    open_browser: Callable[[str], bool] | None = None
    agent_session_id: str | None = None
    agent_question: str | None = None
    agent_session_question: str | None = None
    token_usage: dict[str, int] | None = None
    # the HTTP User-Agent the call came with (set by the transport) and what that and its _meta say about the agent
    user_agent: str | None = None
    agent: dict[str, str] | None = None
    # a call that is only a health check: it answers like any other and leaves no trace
    untraced: bool = False
    # the caller draws views inside its own answer, so no link need be handed to the user
    inline_views: bool = False


def _tool_get_overview(tax: Taxonomy, _call: CallContext, args: dict) -> Any:
    return ctx.overview(tax, args.get("lang", "en"))


def _tool_get_entity(tax: Taxonomy, _call: CallContext, args: dict) -> Any:
    return ctx.entity(tax, args["uri"], args.get("lang", "en"))


def _tool_search_entities(tax: Taxonomy, call: CallContext, args: dict) -> Any:
    hits = ctx.search(tax, args[_ARG_QUERY], int(args.get(_ARG_LIMIT, 20)), args.get("lang", "en"))
    shaped = agent_view.shape_hits(hits, _prefix_table(tax))
    return _told_once(shaped, call.agent_session_id)


def _tool_get_vocabulary(tax: Taxonomy, _call: CallContext, args: dict) -> Any:
    return agent_view.shape_vocabulary(
        ctx.vocabulary(tax),
        predicates=int(args.get(_ARG_PREDICATES, agent_view.AGENT_PREDICATES)),
        types=int(args.get(_ARG_TYPES, agent_view.AGENT_TYPES)),
    )


def _tool_get_timeline(tax: Taxonomy, _call: CallContext, args: dict) -> Any:
    return ctx.timeline(
        tax,
        args.get("uri", ""),
        int(args.get(_ARG_LIMIT, 200)),
        args.get(_ARG_AFTER),
        args.get(_ARG_BEFORE),
    )


def _question_argument(args: dict) -> str | None:
    """The step question a caller passed as an argument: text, at most _QUESTION_MAX characters, else None."""
    value = args.get(_ARG_QUESTION)
    if not isinstance(value, str) or not value.strip() or len(value) > _QUESTION_MAX:
        return None
    return value.strip()


def _optional_int(value: Any) -> int | None:
    return None if value is None else int(value)


def _prefix_table(tax: Taxonomy) -> dict[str, str]:
    """The prefixes this graph is written with, from its (cached) vocabulary; empty if it has none to give."""
    return ctx.known_vocabulary(tax).get("namespaces", {})


def _sparql(
    tax: Taxonomy, call: CallContext, args: dict, query: str, window: agent_view.Window
) -> dict[str, Any]:
    """One run of *query* for this caller, over *window*."""
    return ctx.run_sparql(
        tax,
        query,
        view=args.get("view"),
        base=call.base_url,
        after=args.get(_ARG_AFTER),
        before=args.get(_ARG_BEFORE),
        group=args.get(_ARG_GROUP),
        lane=args.get(_ARG_LANE),
        fold=args.get(_ARG_FOLD),
        limit=window.limit,
        offset=window.offset,
        agent_session_id=call.agent_session_id,
        agent_question=call.agent_question,
        token_usage=call.token_usage,
        agent_session_question=call.agent_session_question,
        agent=call.agent,
    )


_UNDECLARED_PREFIX: Final = re.compile(r"prefix not found|unknown namespace prefix", re.IGNORECASE)


def _failed_on_a_prefix(payload: dict[str, Any]) -> bool:
    """True when the engine refused the query because it uses a prefix the query never declared."""
    # A missing message and an unmatched one read the same here: the default is not observable.
    message = str(payload.get(_MESSAGE, ""))  # pragma: no mutate
    return payload.get(_ERROR) == "query_error" and bool(_UNDECLARED_PREFIX.search(message))


def _known_names(tax: Taxonomy) -> list[str]:
    """The predicates and types the graph uses, as a query writes them: the names a mistyped one is compared with."""
    vocabulary = ctx.known_vocabulary(tax)
    return [
        entry["prefixed"] for key in ("predicates", "types") for entry in vocabulary.get(key, [])
    ]


def _with_unknown_terms(
    answer: dict[str, Any], tax: Taxonomy, query: str, prefixes: Mapping[str, str]
) -> dict[str, Any]:
    """*answer*, a query that found nothing, with the names it uses that the graph has never heard of.

    Advice only: the rows, the count and everything else stay as the engine gave them.
    """
    unknown = schema_check.unknown_terms(source_of(tax), query, prefixes, _known_names(tax))
    return {**answer, "unknown_terms": unknown} if unknown else answer


def _told_once(answer: dict[str, Any], session_id: str | None) -> dict[str, Any]:
    """*answer* with the prefix table cut down to the prefixes this session has not been given yet."""
    if _PREFIXES not in answer:
        return answer
    fresh = _SENT_PREFIXES.unsent(session_id, answer[_PREFIXES])
    rest = {key: value for key, value in answer.items() if key != _PREFIXES}
    return {**rest, _PREFIXES: fresh} if fresh else rest


def _added_prefixes(declared: str, query: str) -> list[str]:
    """The prefixes of the ``PREFIX`` lines put in front of *query* to make *declared*."""
    added = declared[: len(declared) - len(query)]
    return re.findall(r"^PREFIX (\S*):", added, re.MULTILINE)


def _agent_answer(tax: Taxonomy, call: CallContext, args: dict) -> dict[str, Any]:
    """The answer a model is given to a query: a page, URIs written short, a missing prefix declared once."""
    query = args[_ARG_QUERY]
    window = agent_view.agent_window(
        _optional_int(args.get(_ARG_LIMIT)), _optional_int(args.get(_ARG_OFFSET))
    )
    payload = _sparql(tax, call, args, query, window)
    prefixes = _prefix_table(tax)
    declared = declare_prefixes(query, prefixes) if _failed_on_a_prefix(payload) else query
    if declared != query:
        payload = _sparql(tax, call, args, declared, window)
        payload["declared_prefixes"] = _added_prefixes(declared, query)
    if _ERROR in payload:
        return payload
    shaped = agent_view.shape_answer(payload, prefixes)
    if not shaped["rows"]:
        shaped = _with_unknown_terms(shaped, tax, declared, prefixes)
    return _told_once(shaped, call.agent_session_id)


def _with_step_question(call: CallContext, args: dict) -> CallContext:
    """*call*, with the step question the argument gave when _meta gave none: _meta wins, the argument is for
    the clients that cannot set _meta.

    Built with the constructor rather than ``dataclasses.replace``, which static analysers type as a bare
    ``DataclassInstance`` and not as the class it was given.
    """
    question = call.agent_question or _question_argument(args)
    return CallContext(**{**vars(call), "agent_question": question})


def _tool_run_sparql(tax: Taxonomy, call: CallContext, args: dict) -> Any:
    call = _with_step_question(call, args)
    payload = _agent_answer(tax, call, args)
    _add_question_metadata_notice(payload, call)
    # Opening is an MCP-transport concern (whether *this caller* is on ster's own
    # machine), so it lives here rather than in the shared sparql_payload/annotate
    # path the REST endpoint also runs — see test_the_shared_function_is_where_view_is_handled.
    url = payload.get("view_url")
    if url:
        wanted = args.get("open", True) is not False
        opened = bool(wanted and call.open_browser is not None and call.open_browser(url))
        payload["opened"] = opened
        if opened:
            payload.pop("view_hint", None)
        elif call.inline_views:
            payload["view_hint"] = INLINE_HINT
    return payload


def _tool_open_view(_tax: Taxonomy, call: CallContext, args: dict) -> Any:
    # No taxonomy: the tool goes through the HTTP API, never the model.
    return open_view(args, call.api_post, call.open_browser, inline=call.inline_views)


def _tool_get_query_trace(_tax: Taxonomy, _call: CallContext, args: dict) -> Any:
    return ctx.query_trace(args["run_id"])


def _tool_export_query_trace(_tax: Taxonomy, _call: CallContext, args: dict) -> Any:
    return ctx.query_trace(args["run_id"], export=True)


# name → implementation. A registry, so adding a tool is one row plus one entry
# in TOOLS rather than another branch.
_IMPLS: dict[str, Callable[[Taxonomy, CallContext, dict], Any]] = {
    "get_overview": _tool_get_overview,
    "get_entity": _tool_get_entity,
    "search_entities": _tool_search_entities,
    "get_vocabulary": _tool_get_vocabulary,
    "get_timeline": _tool_get_timeline,
    "run_sparql": _tool_run_sparql,
    "open_view": _tool_open_view,
    "get_query_trace": _tool_get_query_trace,
    "export_query_trace": _tool_export_query_trace,
}

# Required arguments per tool, read from the schemas above so the two cannot
# disagree — a hand-kept copy had to name every tool a second time. Checked for
# a clear error before the impl indexes a dict.
_REQUIRED: dict[str, list[str]] = {
    tool["name"]: list(tool["inputSchema"].get("required", [])) for tool in TOOLS
}


def _ok(msg_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _err(msg_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, _MESSAGE: message}}


def _text_result(payload: Any, *, is_error: bool = False) -> dict[str, Any]:
    """Wrap a payload as an MCP tool result (JSON rendered into a text block)."""
    return {
        "content": [
            {"type": "text", "text": json.dumps(payload, ensure_ascii=False, separators=(",", ":"))}
        ],
        "isError": is_error,
    }


# Sent to every client at session start. The MCP spec treats this as a hint for
# the model, which makes it the one place a querying discipline reaches *any*
# agent — not just the ones that support a vendor-specific prompt or skill file.
INSTRUCTIONS = """\
ster serves one RDF file: a SKOS taxonomy, an OWL ontology, or both.

Before writing SPARQL, call get_vocabulary. It reports the predicates, types,
prefixes and language tags this file actually uses. Ontologies differ in
vocabulary, so a query built on assumptions parses cleanly and returns nothing —
labels may be skos:prefLabel or rdfs:label, the hierarchy skos:broader or
rdfs:subClassOf, the labels tagged @fr and not @en.

A reliable order:
  1. get_overview      — how big this file is and what it holds
  2. get_vocabulary    — the predicates and prefixes to build the query from
  3. search_entities   — resolve each name to a real URI; never invent one
  4. run_sparql        — compose using only predicates you have now seen

For every MCP tool call, include both levels of natural-language context in MCP
request metadata:
  "_meta": {
    "com.adeo/agent-session-id": "stable-id-for-the-user-question",
    "com.adeo/agent-session-question": "the original user question",
    "com.adeo/agent-question": "the concise natural-language subquestion for this step"
  }
A client that cannot set _meta can pass the step question as run_sparql's "question"
argument instead.
Reuse the same agent-session-id and agent-session-question for every MCP call
made while answering one user question. Each call's agent-question should
describe only that call's subquestion; do not use one step's question as the
session question. If either question is not supplied, ster asks for it in the
tool response and the trace marks that context as missing.

If available, include token usage for the current agent step:
  "com.adeo/token-usage": {"input": 120, "output": 34, "total": 154}
Token counts are optional and are recorded for observability only.

Zero rows means an assumption was wrong, not that the answer is empty. Re-read
the vocabulary and drop one triple pattern at a time to find the one that
matches nothing.

This server never edits the file: SELECT and ASK only, and update forms are
refused. The one thing it does besides answering is showing a view — `view` on
run_sparql, or open_view — as a map, timeline or graph.

For a graph request, first resolve the named entity and construct a focused
semantic neighborhood rather than dumping every triple. Include the focus,
its types, class hierarchy, declared object-property links, the connected
entities' types, and readable labels. Include the domain and range definitions
of relationships used when the file is OWL. For SKOS, use its discovered
broader/narrower and related predicates instead. Keep the neighborhood bounded
(a few hierarchy levels and one relationship hop by default), and cap large
instance sets. Exclude provenance, source/build metadata, images, logos, URLs,
identifiers, coordinates, geometry, and other literal data unless the user
explicitly asks for them. Build graph queries with an explicit CONSTRUCT
allowlist; never use an unrestricted `?subject ?predicate ?object` pattern.

A view opens itself when it can: on a caller running on the same machine as
ster, `run_sparql`'s `view` and `open_view` open a browser tab on their own and
report `opened: true`. Nothing further is needed there — do not also open or
screenshot the page yourself. When `opened` comes back false (a remote caller,
or nothing on a screen anyone is watching), hand the user `view_url` as a link
instead; opening would do nothing there.

Driving a browser to navigate and screenshot the page is the expensive path —
real image tokens, several round trips — and earns its cost only when the page
itself must be seen: verifying a render, debugging a layout, describing what's
on screen. Not for delivering a view that already opened itself, or a link
handed back in its place.
"""


def _handle_initialize(params: dict, _tax: Taxonomy, _call: CallContext) -> dict[str, Any]:
    from ._version import __version__

    return {
        "protocolVersion": negotiate_version(params.get("protocolVersion")),
        "capabilities": {"tools": {"listChanged": False}},
        "serverInfo": {"name": SERVER_NAME, "version": __version__},
        "instructions": INSTRUCTIONS,
    }


def _handle_tools_list(_params: dict, _tax: Taxonomy, _call: CallContext) -> dict[str, Any]:
    return {"tools": TOOLS}


# the tools that read the whole graph; the others answer from the model already in memory
_NEEDS_GRAPH: Final = frozenset({"get_overview", "get_vocabulary", "run_sparql"})


def _handle_tools_call(params: dict, tax: Taxonomy, call: CallContext) -> dict[str, Any]:
    # Normalise to str: a missing or null name becomes "", which matches no tool
    # and falls through to the unknown_tool result below.
    name = str(params.get("name") or "")
    impl = _IMPLS.get(name)
    if impl is None:
        return _text_result({"error": "unknown_tool", "tool": name}, is_error=True)
    args = params.get("arguments") or {}
    loading = warmup.loading_seconds(tax) if name in _NEEDS_GRAPH else None
    if loading is not None:
        return _text_result(
            {
                _ERROR: warmup.LOADING,
                _MESSAGE: warmup.loading_message(loading),
                "seconds": loading,
            },
            is_error=True,
        )
    missing = next((arg for arg in _REQUIRED.get(name, []) if not args.get(arg)), None)
    if missing:
        return _text_result({"error": "missing_argument", "argument": missing}, is_error=True)
    try:
        if name == "run_sparql":
            answer = impl(tax, call, args)
            # A failed query comes back as an error result, so a client shows it as one.
            return _text_result(answer, is_error=isinstance(answer, dict) and _ERROR in answer)
        if call.untraced:
            return _text_result(impl(tax, call, args))
        return _text_result(_traced_tool_call(name, impl, tax, call, args))
    # A fault inside one tool is reported as an error result; it must not take
    # down the whole JSON-RPC session. It says what kind of fault it was, not just its message.
    except Exception as exc:  # noqa: BLE001
        failure = {_ERROR: "tool_failed", _MESSAGE: str(exc), "error_type": type(exc).__name__}
        return _text_result(failure, is_error=True)


def _traced_tool_call(
    name: str,
    impl: Callable[[Taxonomy, CallContext, dict], Any],
    tax: Taxonomy,
    call: CallContext,
    args: dict,
) -> Any:
    """Record non-SPARQL MCP tools as complete logical query sessions."""
    if not call.agent_question and name in _STEP_QUESTIONS:
        call = replace(call, agent_question=_STEP_QUESTIONS[name])
    recorder = get_recorder()
    trace = recorder.start_run(
        json.dumps({"tool": name, "arguments": args}, ensure_ascii=False),
        transport="mcp",
        tool=name,
        agent_session_id=call.agent_session_id,
        agent_question=call.agent_question,
        agent_session_question=call.agent_session_question,
        token_usage=call.token_usage,
        agent=call.agent,
    )
    step_id = name
    recorder.record(
        Event(
            "step_planned",
            trace.run_id,
            trace.trace_id,
            2,
            step_id=step_id,
            payload={"objective": f"Execute MCP tool {name}."},
        )
    )
    recorder.record(Event("step_started", trace.run_id, trace.trace_id, 3, step_id=step_id))
    try:
        result = impl(tax, call, args)
    except Exception as exc:
        recorder.record(
            Event(
                "step_failed",
                trace.run_id,
                trace.trace_id,
                4,
                step_id=step_id,
                payload={"status": "failed", "error": str(exc), **exception_details(exc)},
            )
        )
        recorder.finish(trace, status="failed", error=str(exc), **exception_details(exc))
        raise
    payload = _tool_result_payload(result)
    recorder.record(
        Event(
            "step_completed",
            trace.run_id,
            trace.trace_id,
            4,
            step_id=step_id,
            payload={"status": "completed", "token_usage": call.token_usage, **payload},
        )
    )
    recorder.finish(trace, status="completed", row_count=payload.get("row_count"))
    if isinstance(result, dict):
        _add_question_metadata_notice(result, call)
    return result


class _SessionMemory:
    """What a bounded number of sessions were already told. The oldest session is forgotten first, and is then
    told again, which costs a few tokens and nothing else."""

    def __init__(self, capacity: int) -> None:
        self._capacity = capacity
        self._told: OrderedDict[str, dict[str, str]] = OrderedDict()
        self._lock = threading.Lock()

    def _record(self, session_id: str) -> tuple[dict[str, str], bool]:
        """What *session_id* was told and whether the session was known. Call with the lock held."""
        known = session_id in self._told
        if known:
            self._told.move_to_end(session_id)
        else:
            self._told[session_id] = {}
            while len(self._told) > self._capacity:
                # Only the key is read, and None is as falsy as False: the oldest goes either way.
                self._told.popitem(last=False)  # pragma: no mutate
        return self._told[session_id], known

    def clear(self) -> None:
        with self._lock:
            self._told.clear()


class _Reminders(_SessionMemory):
    """The sessions that were already told, in full, what question metadata a call should carry."""

    def first_time(self, session_id: str) -> bool:
        """True the first time *session_id* is asked about (and remembers it); False after."""
        with self._lock:
            return not self._record(session_id)[1]


class _SentPrefixes(_SessionMemory):
    """The prefixes each session was already given a table for, so that a table is not sent twice."""

    def unsent(self, session_id: str | None, used: Mapping[str, str]) -> dict[str, str]:
        """The prefixes in *used* this session has not been told yet (all of them without a session)."""
        if session_id is None:
            return dict(used)
        with self._lock:
            told, _known = self._record(session_id)
            fresh = agent_view.unsent_prefixes(used, told)
            told.update(fresh)
            return fresh


_REMINDERS: Final = _Reminders(capacity=512)
_SENT_PREFIXES: Final = _SentPrefixes(capacity=512)


def _add_question_metadata_notice(payload: dict[str, Any], call: CallContext) -> None:
    """Tell an MCP caller which independent question metadata is missing.

    The flags are short and go on every answer that lacks the metadata. The explanation of what to send and where
    is long, so a session that can be recognised gets it once.
    """
    if call.agent_question:
        payload["agent_question"] = call.agent_question
    else:
        payload["agent_question_required"] = True
    if call.agent_session_question:
        payload["agent_session_question"] = call.agent_session_question
    else:
        payload["agent_session_question_required"] = True
    missing = [
        label
        for label, value in (
            ("step question", call.agent_question),
            ("global user goal", call.agent_session_question),
        )
        if not value
    ]
    if not missing:
        return
    if call.agent_session_id is None or _REMINDERS.first_time(call.agent_session_id):
        _spell_out_missing(payload, call, missing)


def _spell_out_missing(payload: dict[str, Any], call: CallContext, missing: list[str]) -> None:
    """The long form: where each missing question goes, and a warning that the trace will be hard to read."""
    if not call.agent_question:
        payload["agent_question_hint"] = (
            "Before the next MCP call, provide this step's concise natural-language "
            "subquestion in _meta.com.adeo/agent-question (run_sparql also takes it as its "
            "'question' argument, for clients that cannot set _meta)."
        )
    if not call.agent_session_question:
        payload["agent_session_question_hint"] = (
            "Before the next MCP call, provide the global user goal "
            "in _meta.com.adeo/agent-session-question."
        )
    payload["warning"] = (
        "The call was answered, but the trace is missing "
        + " and ".join(missing)
        + "; provide both question fields to make the trace readable."
    )


def _tool_result_payload(result: Any) -> dict[str, Any]:
    if not isinstance(result, dict):
        return {"result": result}
    payload: dict[str, Any] = {}
    if "columns" in result:
        payload["columns"] = result["columns"]
    if "rows" in result:
        payload["result_rows"] = result["rows"]
        payload["row_count"] = result.get("row_count", len(result["rows"]))
    elif isinstance(result.get("items"), list):
        payload["result_rows"] = result["items"]
        payload["row_count"] = len(result["items"])
    else:
        payload["result"] = result
    return payload


_METHODS: dict[str, Callable[[dict, Taxonomy, CallContext], dict[str, Any]]] = {
    "initialize": _handle_initialize,
    "tools/list": _handle_tools_list,
    "tools/call": _handle_tools_call,
}


def handle_message(
    message: Any,
    taxonomy: Taxonomy,
    *,
    call: CallContext | None = None,
) -> dict[str, Any] | None:
    """Turn one decoded JSON-RPC *message* into its reply.

    *call* carries what the transport knows about this call — the address it
    arrived on, and what ``open_view`` needs (see CallContext). Without it (tests,
    the TUI) the call knows nothing beyond its arguments.

    Returns None for notifications (no ``id``), which take no reply — the caller
    should answer with an empty HTTP 202.
    """
    if not isinstance(message, dict):
        return _err(None, INVALID_REQUEST, "Request must be a JSON object.")

    method = message.get("method")
    msg_id = message.get("id")
    if not isinstance(method, str):
        return _err(msg_id, INVALID_REQUEST, "Missing method.")
    if msg_id is None:  # a notification, e.g. notifications/initialized
        return None

    handler = _METHODS.get(method)
    if handler is None:
        return _err(msg_id, METHOD_NOT_FOUND, f"Unknown method: {method}")
    # `or {}` would be wrong here: a falsy non-object (``[]``, ``""``) would be
    # coerced to a dict and skip the type check below.
    params = message.get("params")
    if params is None:
        params = {}
    if not isinstance(params, dict):
        return _err(msg_id, INVALID_PARAMS, "params must be an object.")
    metadata = params.get("_meta") or {}
    agent_session_id = _meta_text(metadata, "com.adeo/agent-session-id", _SESSION_ID_MAX)
    agent_question = _meta_text(metadata, "com.adeo/agent-question", _QUESTION_MAX)
    agent_session_question = _meta_text(metadata, "com.adeo/agent-session-question", _QUESTION_MAX)
    token_usage = _normalise_token_usage(metadata.get("com.adeo/token-usage"))
    call = replace(
        call or CallContext(),
        agent_session_id=agent_session_id,
        agent_question=agent_question,
        agent_session_question=agent_session_question
        or (call.agent_session_question if call else None),
        token_usage=token_usage,
        agent=agent_of(call.user_agent if call else None, metadata),
        untraced=metadata.get(UNTRACED_META) is True,
    )
    return _ok(msg_id, handler(params, taxonomy, call))


def _meta_text(metadata: dict, key: str, limit: int) -> str | None:
    """The text a caller put under *key* in its request metadata, or None when it is missing, not text or too long."""
    value = metadata.get(key)
    return value if isinstance(value, str) and len(value) <= limit else None


def _normalise_token_usage(value: Any) -> dict[str, Any] | None:
    """Accept common token field aliases and preserve estimate metadata."""
    if not isinstance(value, dict):
        return None
    aliases = {"input_tokens": "input", "output_tokens": "output", "total_tokens": "total"}
    usage: dict[str, Any] = {}
    for canonical, alias in aliases.items():
        candidate = value.get(canonical, value.get(alias))
        if candidate is not None:
            if not isinstance(candidate, int) or candidate < 0:
                return None
            usage[canonical] = candidate
    if not usage:
        return None
    for key in ("source", "estimated", "model", "estimator"):
        if key in value:
            usage[key] = value[key]
    usage["estimated"] = bool(usage.get("estimated", usage.get("source") == "estimated"))
    usage.setdefault("source", "estimated" if usage["estimated"] else "provider")
    return usage
