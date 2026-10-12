"""The static registry of in-tree plugins (lightweight metadata only).

A :class:`PluginSpec` carries just what the config UI needs to *list* a plugin and
what the loader needs to lazily *find* its implementation — never the implementation
itself. Registering a plugin here must not import its heavy modules or any optional
third-party dependency, so importing this module stays cheap and side-effect-free.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..dependencies import Dependency


@dataclass(frozen=True)
class PluginSpec:
    """Metadata describing one optional in-tree plugin.

    ``id`` is the stable key used in prefs and lazy imports; ``dependency`` is the
    pip requirement the plugin needs (``""`` when it has no extra dependency), used
    by the plugin's own dependency guard / on-demand install flow.
    """

    id: str
    name: str
    description: str
    dependency: str = ""
    module: str = ""  # the import name of that package, when the plugin needs one installed
    extra: str = ""  # the ster extra that installs it (``ster[<extra>]``)

    @property
    def requires(self) -> Dependency | None:
        """The package this plugin needs installed, or None when it needs none."""
        return Dependency(self.module, self.dependency, self.extra) if self.module else None


# The single source of truth for which plugins exist. Order = display order.
_PLUGINS: tuple[PluginSpec, ...] = (
    PluginSpec(
        id="semanticlint",
        name="Semantic Lint",
        description=(
            "Live ontology quality checks: colour entity icons by issue severity, "
            "annotate problems in the detail panel, and show a quality & coverage "
            "overview — the same checks CI runs, surfaced as you edit."
        ),
        dependency="semanticlint>=0.2",
        module="semanticlint",
        extra="semanticlint",
    ),
    PluginSpec(
        id="semanticdiff",
        name="Semantic History",
        description=(
            "Read a tracked RDF file's Git history as additions, changes, renames, "
            "deprecations, and removals rather than as raw text."
        ),
        dependency="rdfdiff>=0.1.1",
        module="semanticdiff",
        extra="rdfdiff",
    ),
    PluginSpec(
        id="mcp",
        name="MCP",
        description=(
            "Record the queries AI agents run on this graph and inspect them as PROV-O "
            "graphs or timelines. Also turns on Talk to graph: a local page where your own "
            "agent answers questions about the graph, opened with the a key or from the main "
            "menu, with its history kept in these traces."
        ),
        dependency="ster.query_trace",
    ),
)


def all_plugins() -> list[PluginSpec]:
    """Every registered plugin, in display order."""
    return list(_PLUGINS)


def get(plugin_id: str) -> PluginSpec | None:
    """The spec for *plugin_id*, or ``None`` when unknown."""
    return next((spec for spec in _PLUGINS if spec.id == plugin_id), None)
