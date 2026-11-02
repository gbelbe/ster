"""The server-app seam takes nothing from the root conftest.

``ster.server_app`` imports no other ster module, so its tests need no fixture. Run alone, with
``pytest tests/server --confcutdir=tests/server``, they pass without the root conftest.
"""
