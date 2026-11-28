"""Enabling/disabling SHACL constraint enforcement on the loaded taxonomy."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path
from typing import Final

from .. import data, lint
from ..choice_modal import ChoiceModal
from ._state import _AppState

_LIT_WARNING: Final = "warning"


class _ShaclMixin(_AppState):
    """Mixin: enabling/disabling SHACL constraint enforcement on the loaded taxonomy."""

    def _enforce_shacl(self, prop_uri: str, path: Path) -> None:
        """Write a SHACL rule making *prop_uri* mandatory on each of its domain classes
        into the nearest shapes file of the project (idempotent), then refresh the lint so the
        rule is enforced live. Warns when the property has no domain to attach it to."""
        import datetime

        shacl = lint.current().shapes

        prop = self.tax.owl_properties.get(prop_uri)
        if prop is None:
            self.notify("Not an OWL property.", severity=_LIT_WARNING)
            return
        if not prop.domains:
            self.notify(
                "This property has no domain — nothing to make it mandatory on.",
                severity=_LIT_WARNING,
            )
            return
        prop_label = prop.label(self.lang) or prop.local_name
        today = datetime.date.today().isoformat()
        rules = [
            shacl.mandatory_property_rule(
                dom,
                prop_uri,
                target_label=data.label_of(self.tax, dom, self.lang),
                prop_label=prop_label,
                date=today,
            )
            for dom in prop.domains
        ]

        def write(home: Path) -> None:
            written = shacl.append_rules(home, rules)
            if not written:
                self.notify(f"“{prop_label}” is already enforced.")
                return
            self.notify(f"Enforced “{prop_label}” as mandatory — {len(written)} SHACL rule(s).")
            self._invalidate_lint()
            self._refresh_lint_async()  # the new rule takes effect on the next lint pass

        self._choose_shapes_home(self.tax.context_file_of(prop_uri) or path, write)

    def _choose_shapes_home(self, entity_file: Path, then: Callable[[Path], None]) -> None:
        """Call *then* with the shapes file a new rule about an entity of *entity_file* goes to: the nearest one
        of the project, or a new one beside the entity's file. Several equally near: the user picks one."""
        assert self._path is not None
        homes = lint.current().shapes.shapes_homes(entity_file, self._path)
        if len(homes) == 1:
            then(homes[0])
            return
        options = [
            (os.path.relpath(home, self._path.parent), str(i)) for i, home in enumerate(homes)
        ]

        def chosen(value: str | None) -> None:
            if value is not None:
                then(homes[int(value)])

        self.push_screen(ChoiceModal("Which shapes file takes the new rule?", options), chosen)

    def _remove_shapes_rules(self, iris: list[str]) -> list[str]:
        """Take the rules *iris* out of every shapes file of the project; the shape IRIs that were found."""
        assert self._path is not None
        shacl = lint.current().shapes
        removed: list[str] = []
        for shapes_file in shacl.shapes_files_of(self._path):
            removed.extend(shacl.remove_rules(shapes_file, iris))
        return removed

    def _unenforce_shacl(self, prop_uri: str, path: Path) -> None:
        """Remove the SHACL rule(s) that make *prop_uri* mandatory (one per domain) from
        whichever shapes file of the project holds it, then refresh the lint."""
        shacl = lint.current().shapes

        prop = self.tax.owl_properties.get(prop_uri)
        if prop is None:
            self.notify("Not an OWL property.", severity=_LIT_WARNING)
            return
        iris = [shacl.shape_iri(dom, prop_uri) for dom in prop.domains]
        removed = self._remove_shapes_rules(iris)
        prop_label = prop.label(self.lang) or prop.local_name
        if not removed:
            self.notify(f"No SHACL rule to remove for “{prop_label}”.")
            return
        self.notify(f"Removed the SHACL rule for “{prop_label}” — {len(removed)} rule(s).")
        self._invalidate_lint()
        self._refresh_lint_async()
