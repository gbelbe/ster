"""Application core for ster — the shared command pipeline every front-end calls.

See docs/architecture/hexagonal-architecture.md. The TUI and the HTTP API build a
``Command`` and call ``TaxonomyService.execute``; the service owns the single
mutate → (validate) → persist → emit transaction so all front-ends behave
identically.
"""

from __future__ import annotations
