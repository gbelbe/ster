# Deploying ster-query

`ster-query` is an MCP server and an API over one SPARQL endpoint, read-only and live. It is configured by
environment variables (or flags), keeps nothing on disk, and needs the endpoint address and the credentials to ask it.
The plan behind it is [ster-query-plan.md](../architecture/ster-query-plan.md).

**Status, read this first.** The views (`open_view`, `show_*`, `/views/*`) are not switched off yet (item 2 of the
plan's first milestone). A view page carries the master token, so **do not expose this service on the public
internet yet**: keep it on a private network, behind a VPN or an identity-aware proxy. The image also carries the
whole `ster` install, terminal interface included; the thin install is the plan's second milestone.

## Run it

```bash
docker build -f deploy/ster-query.Dockerfile --build-arg STER_VERSION=0.108.0 -t ster-query .
docker run --rm -p 8080:8080 \
  -e STER_ENDPOINT=https://store.example/v1/query \
  -e STER_TOKEN="$(openssl rand -base64 32)" \
  ster-query
```

`deploy/ster-query.compose.example.yml` runs it beside a local Oxigraph store. Without `STER_TOKEN` a token is
generated, printed once and kept nowhere.

| Variable | Meaning |
|---|---|
| `STER_ENDPOINT` | the SPARQL endpoint URL (required) |
| `STER_TOKEN` | the bearer token clients send in `Authorization: Bearer ...` |
| `STER_ENDPOINT_USER`, `STER_ENDPOINT_PASSWORD` | login for the endpoint; the password is read from the environment only |
| `STER_ENDPOINT_HEADERS` | headers for the endpoint, one `Name: value` per line |
| `STER_HOST`, `STER_PORT` or `PORT` | bind address (the image sets `0.0.0.0`) and port (`PORT` wins, as on Cloud Run; 8080 by default) |
| `STER_TIMEOUT` | seconds to wait for the endpoint |

Use a read-only login for the endpoint: the service only reads, and a leaked token should not be able to change data.

## On GCP (Cloud Run)

What the image does for it: listens on `$PORT`, runs as a non-root user, needs no writable disk.

- **Secrets**: `STER_TOKEN` and `STER_ENDPOINT_PASSWORD` from Secret Manager, as environment variables of the service.
- **Reaching a private endpoint**: if the endpoint is only reachable from your private network (as the Fluree and
  GraphDB endpoints behind `priv.` host names are), the service needs a route into that network: Direct VPC egress or a
  Serverless VPC Access connector, to a network that can reach it. Not tried here.
- **Request time limit**: a live query may wait up to 5 minutes for a heavy answer while the endpoint keeps
  responding. Cloud Run's default request timeout is also 5 minutes; set the service's timeout above that, or
  expect long queries to be cut by the platform. The 5 minutes is not configurable yet.
- **Who may call it**: the bearer token is the only authentication ster-query has. Cloud Run can also require a Google
  identity (IAM), which most MCP clients cannot send; for now, restrict the network instead (internal ingress).
- **One instance or several**: the protection against overloading the endpoint (one query at a time after trouble,
  the cool-down after repeated timeouts) is kept per process, so several instances do not share it.

## What was checked, and what was not

Checked: the wheel builds from only the files the Dockerfile copies, with no `.git` and a pinned version; it installs
in a clean environment; `ster-query` starts with `PORT` and the variables above, answers `tools/list` with the token,
refuses a request without it with 401, runs a query against a Fluree endpoint, and writes nothing to the home folder.

Not checked: the image itself has not been built (no Docker where this was written), nor deployed to Cloud Run.
