"""The show_<view> tools: one per viz tool ster has enabled, so the page cannot know their names in advance."""

from __future__ import annotations

import unittest

from agent_app import native, runner

SHOW_MAP = "show_map"
RUN_SPARQL, OPEN_VIEW = "run_sparql", "open_view"
AGENT_PREFIX = "mcp__ster__"


class ShowToolsCase(unittest.TestCase):  # noqa: V102
    def test_a_show_tool_is_recognised_with_or_without_the_prefix_an_agent_gives_it(self):
        for name in (SHOW_MAP, f"{AGENT_PREFIX}{SHOW_MAP}", f"ster.{SHOW_MAP}", f"ster-{SHOW_MAP}"):
            self.assertEqual(runner.ster_tool(name), SHOW_MAP, name)

    def test_the_name_of_a_view_with_a_dash_is_a_name_with_an_underscore(self):
        self.assertEqual(runner.ster_tool(f"{AGENT_PREFIX}show_road_map"), "show_road_map")

    def test_a_tool_of_the_fixed_list_is_still_recognised(self):
        self.assertEqual(runner.ster_tool(f"{AGENT_PREFIX}{RUN_SPARQL}"), RUN_SPARQL)
        self.assertEqual(runner.ster_tool(f"{AGENT_PREFIX}{OPEN_VIEW}"), OPEN_VIEW)

    def test_a_name_that_is_not_a_ster_tool_is_returned_as_it_is(self):
        self.assertEqual(runner.ster_tool("web_search"), "web_search")
        self.assertEqual(runner.ster_tool("showcase"), "showcase")

    def test_a_model_of_the_page_is_never_offered_a_tool_that_opens_a_window(self):
        listed = [{"name": RUN_SPARQL}, {"name": SHOW_MAP}, {"name": OPEN_VIEW}]

        offered = [t["function"]["name"] for t in native.tool_definitions(listed)]

        self.assertEqual(offered, [RUN_SPARQL])


if __name__ == "__main__":
    unittest.main()
