"""The fixtures the plugins tests use: the shared taxonomies, nothing else from the tangled conftest.

Run alone, with ``pytest tests/plugins --confcutdir=tests/plugins``, these tests pass without it.
"""

from tests.support.ontology_repo import ontology_repo  # noqa: F401  # fixture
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
