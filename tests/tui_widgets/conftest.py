"""The fixtures the tui_widgets tests use: the shared taxonomies, nothing else from the tangled conftest.

Run alone, with ``pytest tests/tui_widgets --confcutdir=tests/tui_widgets``, these tests pass without it.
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
from tests.support.textual_wait import settle  # noqa: F401  # fixture
from tests.support.update_check import _the_update_check_is_off  # noqa: F401  # autouse fixture
