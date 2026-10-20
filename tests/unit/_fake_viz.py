"""A viz tool that draws anything with a given number of rows, for testing the contract."""

from __future__ import annotations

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


class RecordingHost:
    """A PageHost over a dict, to see what a tool mounted."""

    def __init__(self) -> None:
        self.pages: dict[str, object] = {}
        self.asset_dirs: list[Path] = []

    def page(self, path, handler) -> None:
        self.pages[path] = handler

    def assets(self, directory: Path) -> None:
        self.asset_dirs.append(directory)

    def render(self, path: str, embed: bool = False) -> str:
        return self.pages[path](PageRequest({}, embed))  # type: ignore[operator]
