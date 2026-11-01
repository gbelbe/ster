"""The ontology overview's detail fields, as the TUI draws them."""

from __future__ import annotations

from ster.model import Taxonomy
from ster.nav.logic._fields import DetailField

from .presenters.context import PresenterContext
from .presenters.overview import OntologyOverviewPresenter


def build_tui_ontology_overview_fields(  # noqa: PLR0913  # the arguments its callers have always passed
    taxonomy: Taxonomy,
    lang: str,
    activity: dict | None = None,
    lint: dict | None = None,
    configured_langs: list[str] | None = None,
    metadata: dict | None = None,
) -> list[DetailField]:
    """The ontology overview's detail fields.

    Thin wrapper over :class:`OntologyOverviewPresenter` (the live render path);
    kept so existing callers/tests reach the same presenter-produced fields.
    """
    ctx = PresenterContext(taxonomy, lang, configured_langs, activity, lint, metadata)
    return OntologyOverviewPresenter(ctx, "").render()
