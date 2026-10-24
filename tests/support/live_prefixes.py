"""Helpers shared by the tests of live prefixes (moved out of test_live_prefixes.py, which other tests imported as a library)."""

from __future__ import annotations

import json

from tests.support.live_vocabulary import NS

NAMESPACES_BODY = json.dumps(
    {
        "head": {"vars": ["prefix", "namespace"]},
        "results": {
            "bindings": [
                {"prefix": {"value": "zoo"}, "namespace": {"value": NS}},
            ]
        },
    }
).encode()
