"""Helpers shared by the tests of viz conformance (moved out of test_viz_conformance.py, which other tests imported as a library)."""

from __future__ import annotations

DISCOVERY = "test_discovery"


MOUNT = "test_mount"


OFFER = "test_offer"


UNTRUSTED = "test_untrusted_data"


CHECKS = (
    DISCOVERY,
    "test_isolation",
    OFFER,
    MOUNT,
    "test_pages",
    UNTRUSTED,
    "test_projections",
    "test_clean_start",
)
