"""The graph-http brick takes nothing from the root conftest.

Its tests mount fake viz tools on a bare FastAPI app, so they need the web framework and nothing of ster's
server. Run alone, with ``pytest tests/graph_http --confcutdir=tests/graph_http``, they pass without it.
"""
