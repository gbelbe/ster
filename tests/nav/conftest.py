"""The fixtures the nav tests use: the shared taxonomies, nothing else from the tangled conftest.

Run alone, with ``pytest tests/nav --confcutdir=tests/nav``, these tests pass without it.
"""

from tests.support.taxonomies import (  # noqa: F401  # fixtures
    minimal_turtle,
    simple_taxonomy,
    taxonomy,
    tmp_ttl,
)
