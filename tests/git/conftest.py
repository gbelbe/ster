"""The git brick takes the terminal fixtures from tests/support and nothing from the tangled conftest.

Run alone, with ``pytest tests/git --confcutdir=tests/git``, these tests pass without it.
"""

from tests.support.terminal import (  # noqa: F401  # autouse fixtures
    _a_terminal_is_present,
    _plain_help_output,
)
