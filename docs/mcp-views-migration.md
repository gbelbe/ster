# MCP clients: run_sparql returns data, views have their own tools

*Breaking change, phase 2 of the decoupling plan. For the release notes.*

## What changed

`run_sparql` no longer shows anything. It took `view`, `open`, `after`, `before`, `group`, `lane` and `fold`
and answered with `view_url`, `view_count`, `view_unavailable`, `view_hint`, `view_groupings` and `opened`. All of
those are gone.

| Before | Now |
|---|---|
| `run_sparql {query, view: "map"}` | `run_sparql {query}`, then `show_<view> {query}` for a view named in `links` |
| `view_url`, `view_count` in the answer | `links: [{view, kind, url, count}]` in the answer, one per view that can draw the result; `url`, `count`, `opened` in the answer of a `show_<view>` call |
| `view_unavailable: "<reason>"` | `show_<view>` answers `{view, unavailable: "<reason>"}` |
| a fixed list of views (map, timeline, graph) | one `show_<view>` tool per viz tool enabled on the server; `tools/list` says which |

A call that still passes one of the removed arguments is refused with `argument_removed` and says where to go, so a
client is never left to believe a view was opened.

## Unchanged

`open_view`, `get_timeline` and the REST endpoint `POST /api/sparql_query` (which keeps `view`). `open_view` and
`get_timeline` go when their views become `show_<view>` tools (phase 4).

## For a client or an agent prompt

1. Call `run_sparql` for the data. Read `links` to know which views can draw it.
2. To show one, call its `show_<view>` tool with the same `query` (and its own options, listed in `tools/list`).
3. `opened: true` means the page opened on the user's machine; otherwise hand the user the `url`.

`agent-app` is updated with this change: it recognises the `show_<view>` tools and never offers them to a model
of its own, as it never offers `open_view`.

The expected `tools/list`, `initialize` and one conversation are in `tests/golden/mcp/`.
