"""The page lists the agents that can answer and switches between them without a restart."""

from __future__ import annotations

import sys
import unittest

from agent_app import runner
from test_server import (  # noqa: F401  (the harness the page's end-to-end tests share)
    BridgeCase,
    custom,
)

AGENT = "/api/agent"


def recipe(name, binary=sys.executable):
    return runner.Agent(
        label=name.title(),
        binary=binary,
        command=[binary],
        source=f"{name}.json",
        priority=1,
    )


class Switch(BridgeCase):  # noqa: V102
    def start_with(self, *recipes):
        return self.start(agent=None, recipes=list(recipes))

    def selected(self, bridge):
        return bridge.json("/api/agent-check")[1]["selected"]["label"]

    def test_the_first_agent_set_up_answers_until_another_is_chosen(self):
        bridge = self.start_with(recipe("alpha"), recipe("beta"))
        self.assertEqual(self.selected(bridge), "Alpha")
        self.assertEqual(bridge.json(AGENT, {"agent": "beta.json"})[0], 200)
        self.assertEqual(self.selected(bridge), "Beta")

    def test_the_check_says_which_agents_can_be_chosen(self):
        bridge = self.start_with(recipe("alpha"), recipe("gone", binary="no-such-program-here"))
        check = bridge.json("/api/agent-check")[1]
        self.assertTrue(check["switchable"])
        self.assertEqual([a["usable"] for a in check["agents"]], [True, False])

    def test_an_agent_that_is_not_set_up_cannot_be_chosen(self):
        bridge = self.start_with(recipe("alpha"), recipe("gone", binary="no-such-program-here"))
        self.assertEqual(bridge.json(AGENT, {"agent": "gone.json"})[0], 409)
        self.assertEqual(self.selected(bridge), "Alpha")

    def test_an_unknown_agent_is_refused(self):
        bridge = self.start_with(recipe("alpha"))
        self.assertEqual(bridge.json(AGENT, {"agent": "nope.json"})[0], 404)

    def test_an_agent_given_by_command_is_the_only_one(self):
        script = self.scripts / "a.py"
        script.write_text("print('hi')")
        bridge = self.start(agent=custom(str(script)), recipes=[recipe("alpha")])
        self.assertFalse(bridge.json("/api/agent-check")[1]["switchable"])
        self.assertEqual(bridge.json(AGENT, {"agent": "alpha.json"})[0], 409)


if __name__ == "__main__":
    unittest.main()
