"""The fixtures the query brick uses: the shared taxonomies, the terminal and the mutation sandbox rule, nothing else from the tangled conftest.

Run alone, with ``pytest tests/query --confcutdir=tests/query``, these tests pass without it.
"""

from tests.support.query_sandbox import (  # noqa: F401  # autouse fixture
    _mutation_tests_run_the_query_in_process,
)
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
