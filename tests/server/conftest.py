"""The server-app seam takes nothing from the root conftest.

``ster.server_app`` imports no other ster module, so its tests need no fixture. Run alone, with
``pytest tests/server --confcutdir=tests/server``, they pass without the root conftest.
"""

from tests.support.no_server import _no_process_holds_a_port  # noqa: E402,F401  # an autouse fixture: no stray process on the machine changes what a test says
