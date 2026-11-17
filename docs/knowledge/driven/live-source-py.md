---
type: Tool
title: live_source
description: A source that asks the SPARQL endpoint for each query instead of holding a copy of its graph.
code:
- ster/live_source.py
relations:
  imports:
  - /application/graph-source-py.md
  - /application/query-fault-py.md
  - /application/query-shaping-py.md
  - /domain/model-py.md
  - /driven/live-guard-py.md
  - /driven/sparql-endpoint-py.md
  - /driven/sparql-query.md
  - /shared/init-py.md
---
# live_source

A source that asks the SPARQL endpoint for each query instead of holding a copy of its graph.

Imports: [graph_source](../application/graph-source-py.md), [query_fault](../application/query-fault-py.md), [query_shaping](../application/query-shaping-py.md), [model](../domain/model-py.md), [live_guard](live-guard-py.md), [sparql_endpoint](sparql-endpoint-py.md), [sparql_query](sparql-query.md), [__init__](../shared/init-py.md).
