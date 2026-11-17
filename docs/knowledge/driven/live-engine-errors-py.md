---
type: Tool
title: live_engine_errors
description: Telling an agent that an endpoint's own engine is failing, so it does not read that as a
  mistake in its SPARQL.
code:
- ster/live_engine_errors.py
relations:
  imports:
  - /driven/sparql-endpoint-py.md
  - /shared/init-py.md
---
# live_engine_errors

Telling an agent that an endpoint's own engine is failing, so it does not read that as a mistake in its SPARQL.

Imports: [sparql_endpoint](sparql-endpoint-py.md), [__init__](../shared/init-py.md).
