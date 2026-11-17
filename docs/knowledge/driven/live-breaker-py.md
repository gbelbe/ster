---
type: Tool
title: live_breaker
description: Leaving a live endpoint alone while it times out, so ster does not add to the load that is
  sinking it.
code:
- ster/live_breaker.py
relations:
  imports:
  - /application/query-fault-py.md
  - /driven/sparql-endpoint-py.md
  - /shared/init-py.md
---
# live_breaker

Leaving a live endpoint alone while it times out, so ster does not add to the load that is sinking it.

Imports: [query_fault](../application/query-fault-py.md), [sparql_endpoint](sparql-endpoint-py.md), [__init__](../shared/init-py.md).
