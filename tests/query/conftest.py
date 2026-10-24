"""The fixtures the query brick uses: the shared taxonomies, nothing else from the root conftest.

Run alone, with ``pytest tests/query --confcutdir=tests/query``, these tests pass without it.
"""

from tests.support.taxonomies import (  # noqa: F401  # fixtures
    minimal_turtle,
    simple_taxonomy,
    taxonomy,
    tmp_ttl,
)
