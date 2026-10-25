"""The live brick: the state a live endpoint leaves behind, forgotten around each test.

Run alone, with ``pytest tests/live --confcutdir=tests/live``, these tests pass without the root conftest.
"""

from tests.support.live_state import fresh_live_state  # noqa: F401  # autouse fixture
