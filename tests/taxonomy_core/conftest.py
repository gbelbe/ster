"""The fixtures taxonomy-core's tests use: its own, and nothing from ``tests/tangled/conftest.py``,
which is for the tests not yet in a brick.

Run alone, with ``pytest tests/taxonomy_core --confcutdir=tests/taxonomy_core``, this brick's tests pass
without the rest of ster.
"""

from tests.support.taxonomies import (  # noqa: F401  # fixtures
    minimal_turtle,
    simple_taxonomy,
    taxonomy,
    tmp_ttl,
)
from tests.support.terminal import (  # noqa: F401  # autouse fixtures
    _a_terminal_is_present,
    _plain_help_output,
)
