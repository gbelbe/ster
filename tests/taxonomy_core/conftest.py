"""The fixtures taxonomy-core's tests use: its own, and nothing from the root ``tests/conftest.py``.

Run alone, with ``pytest tests/taxonomy_core --confcutdir=tests/taxonomy_core``, this brick's tests pass
without the root conftest and so without the rest of ster.
"""

from tests.support.taxonomies import (  # noqa: F401  # fixtures
    minimal_turtle,
    simple_taxonomy,
    taxonomy,
    tmp_ttl,
)
