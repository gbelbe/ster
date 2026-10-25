"""The graph-api brick takes nothing from the root conftest.

Its tests build small taxonomies in memory and hand the service fakes for what it leans on. Run alone, with
``pytest tests/graph_api --confcutdir=tests/graph_api``, they pass without it.
"""
