"""The GitHub Copilot CLI recipe: the command it builds, and what its rules make of a recorded run
(`copilot -p ... --output-format=json`). The fixture is a real run with ster as its only tool, scrubbed of the
other MCP servers the user had configured."""

from __future__ import annotations

import functools
import json
import unittest
from pathlib import Path

from agent_app import runner
from helpers import WEB, translate_recorded

RECIPE = next(a for a in runner.load_recipes(WEB / "recipes") if a.source == "copilot.json")
FIXTURE = Path(__file__).parent / "fixtures" / "copilot_stream.jsonl"
MCP_FLAG = "--additional-mcp-config="

translate = functools.partial(translate_recorded, RECIPE)


def invocation(**kw):
    args = {
        "prompt": "why?",
        "system_prompt": "be brief",
        "session": None,
        "model": None,
        "ster_url": "http://h/mcp",
        "ster_token": "SECRET-TOKEN",
        "recipes_dir": Path("/r"),
    }
    return runner.Invocation(**{**args, **kw})


class Command(unittest.TestCase):  # noqa: V102
    def test_the_recipe_is_found_by_its_program(self):
        self.assertEqual(
            (RECIPE.label, RECIPE.binary, RECIPE.output),
            ("GitHub Copilot CLI", "copilot", "events"),
        )

    def test_only_ster_tools_are_offered_and_allowed(self):
        argv = RECIPE.argv(invocation())
        self.assertIn("--available-tools=ster", argv)
        self.assertIn("--allow-tool=ster", argv)
        self.assertIn("--deny-tool=shell,write,url,read", argv)
        self.assertIn("--no-custom-instructions", argv)

    def test_ster_is_given_for_this_run_with_every_tool(self):
        [flag] = [t for t in RECIPE.argv(invocation()) if t.startswith(MCP_FLAG)]
        ster = json.loads(flag.removeprefix(MCP_FLAG))["mcpServers"]["ster"]
        self.assertEqual(
            (ster["type"], ster["url"], ster["tools"]), ("http", "http://h/mcp", ["*"])
        )
        self.assertEqual(
            ster["headers"],
            {
                "Authorization": "Bearer ${STER_TOKEN}",
                "X-Ster-Views": "inline",
                "X-Ster-Session-Question": "${STER_SESSION_QUESTION}",
            },
        )

    def test_the_token_and_question_go_through_the_environment_not_the_command(self):
        inv = invocation(prompt="why? a&b")
        self.assertNotIn("SECRET-TOKEN", " ".join(RECIPE.argv(inv)))
        self.assertEqual(
            RECIPE.environment(inv),
            {"STER_TOKEN": "SECRET-TOKEN", "STER_SESSION_QUESTION": "why%3F%20a%26b"},
        )

    def test_resume_and_model_only_when_asked(self):
        plain = RECIPE.argv(invocation())
        self.assertFalse(any(t.startswith(("--resume", "--model")) for t in plain))
        argv = RECIPE.argv(invocation(session="s1", model="gpt-x"))
        self.assertEqual(argv[-2:], ["--resume=s1", "--model=gpt-x"])


class RecordedRun(unittest.TestCase):  # noqa: V102
    @classmethod
    def setUpClass(cls):
        cls.events = translate(FIXTURE.read_text())

    def kinds(self, kind):
        return [e for e in self.events if e["e"] == kind]

    def test_each_model_call_is_a_step_with_its_model(self):
        self.assertEqual(
            [(e["step"], e["model"]) for e in self.kinds("step_start")],
            [("0", "claude-sonnet-5.5"), ("1", "claude-sonnet-5.5")],
        )

    def test_the_query_is_a_call_of_the_first_step_and_its_result_is_sters_reply(self):
        [call], [res] = self.kinds("tool_call"), self.kinds("tool_result")
        self.assertEqual((call["step"], runner.ster_tool(call["name"])), ("0", "run_sparql"))
        self.assertEqual(call["input"]["question"], "Count the OWL classes")
        self.assertEqual(res["id"], call["id"])
        self.assertIn(
            '"run_id":"run-', res["text"]
        )  # unmodified: the page joins it to ster's trace
        self.assertFalse(res["is_error"])

    def test_the_answer_text_belongs_to_the_last_step(self):
        texts = self.kinds("text_delta")
        self.assertEqual({e["step"] for e in texts}, {"1"})
        self.assertEqual("".join(e["text"] for e in texts), "The file contains 22 OWL classes.")

    def test_the_run_total_is_reported_on_the_last_step(self):
        self.assertEqual(
            self.kinds("usage"),
            [
                {
                    "e": "usage",
                    "step": "1",
                    "input": 6,
                    "output": 151,
                    "cache_read": 11196,
                    "cache_write": 2737,
                }
            ],
        )

    def test_done_carries_the_final_answer_and_the_session_to_resume(self):
        self.assertEqual(
            self.kinds("done"),
            [
                {
                    "e": "done",
                    "status": "completed",
                    "answer": "The file contains 22 OWL classes.",
                    "session_id": "384cd500-ba14-4a82-a8d0-f69f9278f39b",
                    "duration_ms": 5172,
                }
            ],
        )

    def test_the_session_is_announced_so_follow_ups_count_as_reported_regression(self):
        # root cause: the session id was only on "done"; the page's contract looks for a "session" event
        self.assertEqual(
            self.kinds("session"),
            [{"e": "session", "session_id": "384cd500-ba14-4a82-a8d0-f69f9278f39b"}],
        )
        self.assertTrue(runner.contract(self.events)["observed"]["resume"])


class Robustness(unittest.TestCase):  # noqa: V102
    def test_a_failed_tool_call_is_an_error_result(self):
        line = {
            "type": "tool.execution_complete",
            "data": {"toolCallId": "c", "success": False, "error": {"message": "bad query"}},
        }
        self.assertEqual(
            translate(json.dumps(line)),
            [{"e": "tool_result", "id": "c", "text": "bad query", "is_error": True}],
        )

    def test_a_non_zero_exit_is_an_error(self):
        line = {"type": "result", "sessionId": "s", "exitCode": 1}
        [done] = [e for e in translate(json.dumps(line)) if e["e"] == "done"]
        self.assertEqual((done["status"], done["session_id"]), ("error", "s"))

    def test_lines_of_a_kind_it_does_not_know_are_ignored(self):
        self.assertEqual(
            translate(json.dumps({"type": "session.mcp_server_status_changed"}) + "\nnot json"), []
        )


if __name__ == "__main__":
    unittest.main()
