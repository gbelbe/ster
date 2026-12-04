"""The lint the TUI shows and the SHACL rules it authors, behind one port.

The TUI depends on :class:`Lint` only; it names no plugin module. The composition root installs the real one with
:func:`install` (the lint's, ``ster.plugins.lint.service``); until then :func:`current` answers
that no lint is active and nothing is found; the rule authoring it cannot do is refused by name.

The facets keep the names of the plugin's modules (``config``, ``report``, ``fixes``, ``shapes``), so a call reads
``lint.current().config.load_config()``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol

NOT_INSTALLED = "no lint is installed: the composition root installs one."


class LintConfig(Protocol):  # noqa: V102  # the lint plugin implements it
    """What lint checks and enforces, as the user set it."""

    def load_config(self) -> dict: ...  # noqa: V105  # the lint plugin implements it

    def save_config(self, config: dict) -> None: ...  # noqa: V105  # the lint plugin implements it

    def feature_enabled(self, name: str) -> bool: ...  # noqa: V105  # the lint plugin implements it

    def write_onto_ci(self, directory: Path) -> Path: ...  # noqa: V105  # the lint plugin implements it


class LintReport(Protocol):  # noqa: V102  # the lint plugin implements it
    """Lint issues grouped for the tree and the overview."""

    def issues_by_subject(self, issues: list[dict]) -> dict[str, list[dict]]: ...  # noqa: V105  # implemented by the plugin

    def worst_by_subject(self, issues: list[dict]) -> dict[str, str]: ...  # noqa: V105  # implemented by the plugin

    def issue_summary(self, issues: list[dict]) -> str | None: ...  # noqa: V105  # implemented by the plugin


class LintFixes(Protocol):  # noqa: V102  # the lint plugin implements it
    """The errors that block a save, and what would fix each."""

    def blocking_errors(self, issues: list[dict]) -> list[dict]: ...  # noqa: V105  # implemented by the plugin

    def fix_for(self, issue: dict, tax: Any) -> Any: ...  # noqa: V105  # implemented by the plugin

    def commands_for(self, issue: dict, tax: Any, path: Path, choice: str = "") -> list: ...  # noqa: V105  # implemented by the plugin


class LintShapes(Protocol):  # noqa: V102  # the lint plugin implements it
    """The SHACL rules the user can add to the file's shapes, and take away."""

    def shapes_homes(self, entity_file: Path, project_file: Path) -> list[Path]: ...  # noqa: V105  # implemented by the plugin

    def shapes_files_of(self, project_file: Path) -> list[Path]: ...  # noqa: V105  # implemented by the plugin

    def shape_iri(self, target_uri: str, prop_uri: str) -> str: ...  # noqa: V105  # implemented by the plugin

    def mandatory_property_rule(  # noqa: V105  # implemented by the plugin
        self,
        target_uri: str,  # noqa: V107  # implemented by the plugin
        prop_uri: str,  # noqa: V107  # implemented by the plugin
        *,
        target_label: str,  # noqa: V107  # implemented by the plugin
        prop_label: str,  # noqa: V107  # implemented by the plugin
        date: str,  # noqa: V107  # implemented by the plugin
    ) -> tuple[str, str]: ...

    def mandatory_on_node_rule(  # noqa: V105  # implemented by the plugin
        self,
        node_uri: str,  # noqa: V107  # implemented by the plugin
        prop_uri: str,  # noqa: V107  # implemented by the plugin
        *,
        node_label: str,  # noqa: V107  # implemented by the plugin
        prop_label: str,  # noqa: V107  # implemented by the plugin
        date: str,  # noqa: V107  # implemented by the plugin
    ) -> tuple[str, str]: ...

    def append_rules(self, shapes_path: Path, rules: list[tuple[str, str]]) -> list[str]: ...  # noqa: V105  # implemented by the plugin

    def remove_rules(self, shapes_path: Path, shape_iris: list[str]) -> list[str]: ...  # noqa: V105  # implemented by the plugin


class Lint(Protocol):  # noqa: V102  # the lint plugin implements it
    """The lint of a file, and the rules that can be added to it."""

    @property
    def config(self) -> LintConfig: ...  # noqa: V105  # the lint plugin implements it

    @property
    def report(self) -> LintReport: ...  # noqa: V105  # the lint plugin implements it

    @property
    def fixes(self) -> LintFixes: ...  # noqa: V105  # the lint plugin implements it

    @property
    def shapes(self) -> LintShapes: ...  # noqa: V105  # the lint plugin implements it

    def is_active(self) -> bool: ...  # noqa: V105  # the lint plugin implements it

    def enforce_active(self) -> bool: ...  # noqa: V105  # the lint plugin implements it

    def server_program(self) -> Path | None: ...  # noqa: V105  # the lint plugin implements it

    def overview(  # noqa: V105  # implemented by the plugin
        self,
        path: Path,  # noqa: V107  # implemented by the plugin
        context: tuple[Path, ...] = (),  # noqa: V107  # implemented by the plugin
    ) -> tuple[dict[str, int], list[dict[str, str]]]: ...


class _NoConfig:
    """No lint config: no feature is on."""

    def load_config(self) -> dict:
        return {}

    def save_config(self, _config: dict) -> None:
        return None

    def feature_enabled(self, _name: str) -> bool:
        return False

    def write_onto_ci(self, _directory: Path) -> Path:
        raise LookupError(NOT_INSTALLED)


class _NoReport:
    """No lint, so no issue to group."""

    def issues_by_subject(self, _issues: list[dict]) -> dict[str, list[dict]]:
        return {}

    def worst_by_subject(self, _issues: list[dict]) -> dict[str, str]:
        return {}

    def issue_summary(self, _issues: list[dict]) -> str | None:
        return None


class _NoFixes:
    """No lint, so nothing blocks a save and nothing is fixed."""

    def blocking_errors(self, _issues: list[dict]) -> list[dict]:
        return []

    def fix_for(self, _issue: dict, _tax: Any) -> Any:
        return None

    def commands_for(self, _issue: dict, _tax: Any, _path: Path, _choice: str = "") -> list:
        return []


class NoLint:
    """No lint: nothing is active and nothing is found; writing a SHACL rule is refused, for it needs the plugin."""

    config = _NoConfig()
    report = _NoReport()
    fixes = _NoFixes()

    def is_active(self) -> bool:
        return False

    def enforce_active(self) -> bool:
        return False

    def server_program(self) -> Path | None:
        return None

    def overview(
        self, _path: Path, _context: tuple[Path, ...] = ()
    ) -> tuple[dict[str, int], list[dict[str, str]]]:
        return {}, []

    def __getattr__(self, name: str) -> Any:
        raise LookupError(NOT_INSTALLED)


_installed: Lint | None = None


def install(lint: Lint | None) -> None:
    """Make *lint* the one the TUI uses; None goes back to no lint."""
    global _installed  # noqa: PLW0603
    _installed = lint


def current() -> Lint:
    """The installed lint, or one that is not active."""
    return _installed if _installed is not None else NoLint()  # type: ignore[return-value]
