"""A viz tool that draws anything with a given number of rows, for testing the contract."""

from __future__ import annotations

from html import escape
from pathlib import Path

from ster.result_profile import ResultProfile
from ster.viz_tool import (
    CONTRACT_VERSION,
    PageHost,
    PageRequest,
    Sample,
    ToolSamples,
    ViewDescriptor,
    ViewOffer,
    ViewRequest,
)


class FakeTool:
    """Offers a link when the result has rows, a reason when it has none."""

    def __init__(self, name: str = "fake", kind: str = "table", version: int = CONTRACT_VERSION):
        self.descriptor = ViewDescriptor(
            name=name, kind=kind, label=name.title(), contract_version=version
        )

    def offer(self, profile: ResultProfile, request: ViewRequest) -> ViewOffer:
        if not profile.row_count:
            return ViewOffer.refusal("no rows — run a query that returns some")
        return ViewOffer.link(f"{request.base_url}/views/{self.descriptor.name}", profile.row_count)

    def mount(self, host: PageHost) -> None:
        host.page("/", lambda request: f"<p>{self.descriptor.name} {request.embed}</p>")
        host.assets(Path(__file__).parent)

    def samples(self) -> ToolSamples:  # noqa: V105  # called by the conformance suite
        some = Sample("some", ("x",), (("a",),))
        return ToolSamples(shows=(some,), does_not_show=(Sample("none", ("x",), ()),))


class RecordingHost:  # noqa: V103  # used by the tool tests
    """A PageHost over a dict, to see what a tool mounted."""

    def __init__(self) -> None:
        self.pages: dict[str, object] = {}
        self.asset_dirs: list[Path] = []
        self.apis: dict[str, object] = {}

    def page(self, path, handler) -> None:
        self.pages[path] = handler

    def assets(self, directory: Path) -> None:
        self.asset_dirs.append(directory)

    def api(self, path, handler) -> None:
        self.apis[path] = handler

    def render(self, path: str, embed: bool = False) -> str:
        return self.pages[path](PageRequest({}, embed))  # type: ignore[operator]


class EscapingTool(FakeTool):  # noqa: V103  # used by the conformance tests
    """A well-behaved tool: it escapes what it is given, and says which cells would break a page."""

    def mount(self, host: PageHost) -> None:
        host.page("/", lambda request: f"<p>{escape(request.query.get('q', ''))}</p>")

    def samples(self) -> ToolSamples:
        base = super().samples()
        hostile = Sample("hostile", ("x",), (('<b onclick="x">',),))
        return ToolSamples(base.shows, base.does_not_show, (hostile,))
