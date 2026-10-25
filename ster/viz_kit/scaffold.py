"""The skeleton ``ster viz new <name>`` writes: a viz tool that already passes the conformance suite.

The generated tool is deliberately small and honest: it offers a link when the result has rows,
mounts one page that escapes what it is given, and ships the three-line conformance test. An
author starts from something that works and a suite that stays green while they change it, and
the suite tells them what a change breaks.

Pure text: :func:`render` returns the files, :func:`create` writes them. Neither imports the
web framework, the TUI or the editor model.
"""

from __future__ import annotations

from pathlib import Path
from string import Template

from ster.viz_tool import ViewDescriptor

_PYPROJECT = Template(
    """\
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "ster-viz-$name"
version = "0.1.0"
description = "A ster viz tool: $name"
requires-python = ">=3.12"
dependencies = ["ster"]

[project.entry-points."ster.viz_tools"]
$name = "$package:$cls"

[tool.hatch.build.targets.wheel]
packages = ["src/$package"]
"""
)

_TOOL = Template(
    '''\
"""The viz tool "$name"."""

from __future__ import annotations

from html import escape
from pathlib import Path

from ster.result_profile import ResultProfile
from ster.viz_tool import (
    PageHost,
    PageRequest,
    Sample,
    ToolSamples,
    ViewDescriptor,
    ViewOffer,
    ViewRequest,
)

STATIC = Path(__file__).parent / "static"


class $cls:
    """Draws a result as $name."""

    descriptor = ViewDescriptor(
        name="$name",
        kind="$name",
        label="$label",
        description="Draw a query result as $name.",
    )

    def offer(self, profile: ResultProfile, request: ViewRequest) -> ViewOffer:
        """A link when there is something to draw, else the reason and what would fix it."""
        if not profile.row_count:
            return ViewOffer.refusal("the result has no rows: run a query that returns some")
        return ViewOffer.link(f"{request.base_url}/views/$name", profile.row_count)

    def mount(self, host: PageHost) -> None:
        host.page("/", self._page)
        host.assets(STATIC)

    def samples(self) -> ToolSamples:
        return ToolSamples(
            shows=(Sample("one row", ("name",), (("Lille",),)),),
            does_not_show=(Sample("no rows", ("name",), ()),),
            hostile=(Sample("markup", ("name",), (('<script>alert("x")</script>',),)),),
        )

    @staticmethod
    def _page(request: PageRequest) -> str:
        query = escape(request.query.get("q", ""))
        frame = "" if request.embed else "<h1>$label</h1>"
        return f"<!doctype html><title>$label</title>{frame}<pre>{query}</pre>"
'''
)

_TEST = Template(
    '''\
"""The conformance suite: what any ster viz tool must pass. Install the tool first (pip install -e .)."""

from ster.viz_kit.testing import VizToolConformance


class Test$cls(VizToolConformance):
    tool = "$name"
'''
)

_README = Template(
    """\
# ster-viz-$name

A viz tool for ster, from `ster viz new $name`.

    pip install -e .
    pytest            # the conformance suite: eight checks

Edit `offer` (when can this result be drawn?), the page in `mount`, and the samples. The suite
stays green while you do, and says what a change breaks.
"""
)


def _words(name: str) -> str:
    return " ".join(part.capitalize() for part in name.split("-"))


def render(name: str) -> dict[str, str]:
    """The files of a new tool called *name*, by path relative to its folder.

    Raises ``ValueError`` when *name* is not a valid view name (see
    :class:`~ster.viz_tool.ViewDescriptor`).
    """
    ViewDescriptor(name=name, kind=name, label=_words(name))
    package = "ster_viz_" + name.replace("-", "_")
    values = {
        "name": name,
        "package": package,
        "cls": _words(name).replace(" ", "") + "Tool",
        "label": _words(name),
    }
    return {
        "pyproject.toml": _PYPROJECT.substitute(values),
        "README.md": _README.substitute(values),
        f"src/{package}/__init__.py": _TOOL.substitute(values),
        f"src/{package}/static/{name}.css": f"/* styles of {name} */\n",
        "tests/tangled/test_conformance.py": _TEST.substitute(values),
    }


def create(name: str, parent: Path) -> Path:
    """Write the skeleton of *name* under *parent* and return its folder.

    Refuses to touch a folder that already exists: a scaffold must never overwrite work.
    """
    files = render(name)
    folder = parent / f"ster-viz-{name}"
    if folder.exists():
        raise FileExistsError(f"{folder} already exists")
    for relative, text in files.items():
        target = folder / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return folder
