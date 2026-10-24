"""The endpoint brick: a throwaway SPARQL endpoint, nothing else from the root conftest.

Run alone, with ``pytest tests/endpoint --confcutdir=tests/endpoint``, these tests pass without it.
"""

from tests.support.endpoint import serve  # noqa: F401  # fixture
