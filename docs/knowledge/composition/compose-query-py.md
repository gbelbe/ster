---
type: Tool
title: compose_query
description: 'The composition root of ster-query: an MCP server and an API over one SPARQL endpoint, configured
  by flags or the environment.'
code:
- ster/compose_query.py
relations:
  imports:
  - /application/serve-target-py.md
  - /application/server-app-py.md
  - /driven/api-server-py.md
  - /driven/sparql-endpoint-py.md
  - /driving/api-py.md
  - /shared/init-py.md
---
# compose_query

The composition root of ster-query: an MCP server and an API over one SPARQL endpoint, configured by flags or the environment.

`ster` is a terminal editor that can also serve; `ster-query` is for a machine that only answers questions. Its whole data source is an endpoint address and the credentials to ask it: no terminal interface, no file, no state in the home folder. Every setting has a flag and a variable (a flag wins); the endpoint password is read only from the environment, and a token that is not given is generated and printed once. It imports neither the TUI, the `typer` command line nor the plugins, so the install that runs it can leave them out.

Imports: [serve_target](../application/serve-target-py.md), [server_app](../application/server-app-py.md), [api_server](../driven/api-server-py.md), [sparql_endpoint](../driven/sparql-endpoint-py.md), [api](../driving/api-py.md), [__init__](../shared/init-py.md).
