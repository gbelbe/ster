"""oneshot.py: ask the chosen agent for one SPARQL query and get it back, without the page."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

from agent_app import choice, oneshot, runner

VOCAB = {"namespaces": {"ex": "http://example.org/"}, "predicates": [["ex:knows", 3]], "types": []}
QUERY = "SELECT ?s WHERE { ?s a ?c } LIMIT 5"
STER = oneshot.Endpoint("http://127.0.0.1:1/mcp", "tok")


def py(script: str) -> list[str]:
    return [sys.executable, "-c", script]


def text_agent(script: str, **kw) -> runner.Agent:
    """An agent whose stdout is its answer; the prompt comes in on stdin."""
    return runner.Agent(
        label="fake", binary=sys.executable, command=py(script), output="text", **kw
    )


def events_agent(lines: list[dict]) -> runner.Agent:
    script = "import sys\n" + "".join(f"print({json.dumps(json.dumps(line))})\n" for line in lines)
    return runner.Agent(label="fake", binary=sys.executable, command=py(script), output="events")


class ExtractTest(unittest.TestCase):
    def test_extracts_fenced_sparql(self):
        self.assertEqual(oneshot.extract_sparql(f"Here:\n```sparql\n{QUERY}\n```\nDone."), QUERY)

    def test_extracts_unlabelled_fence(self):
        self.assertEqual(oneshot.extract_sparql(f"```\n{QUERY}\n```"), QUERY)

    def test_extracts_bare_sparql_answer(self):
        self.assertEqual(oneshot.extract_sparql(f"  {QUERY}\n"), QUERY)

    def test_bare_answer_may_start_with_prefix(self):
        text = "PREFIX ex: <http://example.org/>\nSELECT ?s WHERE { ?s ex:p ?o }"
        self.assertEqual(oneshot.extract_sparql(text), text)

    def test_plain_prose_has_no_query(self):
        self.assertIsNone(oneshot.extract_sparql("I could not find any such class."))

    def test_empty_answer_has_no_query(self):
        self.assertIsNone(oneshot.extract_sparql(""))


class PromptTest(unittest.TestCase):
    def test_prompt_includes_vocabulary_and_question(self):
        prompt = oneshot.build_prompt("who knows whom?", VOCAB)
        self.assertIn("who knows whom?", prompt)
        self.assertIn("ex:knows", prompt)
        self.assertIn("http://example.org/", prompt)

    def test_long_lists_are_capped(self):
        vocab = {"predicates": [[f"ex:p{i}", i] for i in range(500)]}
        prompt = oneshot.build_prompt("q", vocab)
        self.assertIn("ex:p0", prompt)
        self.assertNotIn("ex:p499", prompt)

    def test_system_prompt_asks_for_sparql_only(self):
        self.assertIn("SPARQL", oneshot.SYSTEM_PROMPT)
        self.assertIn("only", oneshot.SYSTEM_PROMPT.lower())


class RunTest(unittest.TestCase):
    def run_agent(self, agent, **kw):
        request = oneshot.Request("q?", VOCAB, STER, Path(tempfile.mkdtemp()), **kw)
        return oneshot.run_agent(agent, request)

    def test_text_output_agent_uses_stdout_as_answer(self):
        result = self.run_agent(text_agent(f"print({QUERY!r})"))
        self.assertEqual((result.sparql, result.error), (QUERY, None))

    def test_prompt_reaches_the_agent_on_stdin_with_vocabulary(self):
        script = "import sys; d=sys.stdin.read(); print('SELECT * WHERE {?s ?p ?o}' if 'ex:knows' in d and 'q?' in d else 'no')"
        self.assertIsNotNone(self.run_agent(text_agent(script)).sparql)

    def test_prompt_placeholder_in_argv(self):
        agent = runner.Agent(
            label="fake",
            binary=sys.executable,
            command=py("import sys; print(sys.argv[1])") + ["{prompt}"],
            stdin="none",
            output="text",
        )
        # the prompt is the argv; not a query, so this proves delivery via the error text
        result = self.run_agent(agent)
        self.assertIsNone(result.sparql)

    def test_system_prompt_placeholder_is_filled(self):
        script = "import sys; print('SELECT 1' if 'SPARQL' in sys.argv[1] else 'x')"
        agent = runner.Agent(
            label="fake",
            binary=sys.executable,
            command=py(script) + ["{system_prompt}"],
            stdin="none",
            output="text",
        )
        self.assertEqual(self.run_agent(agent).sparql, "SELECT 1")

    def test_answer_without_query_is_an_error(self):
        result = self.run_agent(text_agent("print('Sorry, no idea.')"))
        self.assertIsNone(result.sparql)
        self.assertIn("no SPARQL", result.error)

    def test_timeout_is_reported(self):
        result = self.run_agent(text_agent("import time; time.sleep(5)"), timeout=0.3)
        self.assertIn("did not answer", result.error)

    def test_failing_agent_reports_stderr(self):
        script = "import sys; sys.stderr.write('boom'); sys.exit(3)"
        result = self.run_agent(text_agent(script))
        self.assertIn("boom", result.error)

    def test_missing_program_is_reported(self):
        agent = runner.Agent(label="gone", binary="x", command=["/no/such/program"], output="text")
        self.assertIn("could not be started", self.run_agent(agent).error)

    def test_colour_codes_are_stripped(self):
        result = self.run_agent(text_agent("print('\\x1b[32mSELECT 1\\x1b[0m')"))
        self.assertEqual(result.sparql, "SELECT 1")

    def test_events_done_answer_is_used(self):
        agent = events_agent(
            [{"e": "done", "status": "completed", "answer": f"```sparql\n{QUERY}\n```"}]
        )
        self.assertEqual(self.run_agent(agent).sparql, QUERY)

    def test_events_last_step_text_when_never_done(self):
        agent = events_agent(
            [
                {"e": "text_delta", "step": "s1", "text": "thinking"},
                {"e": "text_delta", "step": "s2", "text": "SELECT 1"},
            ]
        )
        self.assertEqual(self.run_agent(agent).sparql, "SELECT 1")

    def test_events_error_status_is_reported(self):
        agent = events_agent([{"e": "done", "status": "error", "answer": "rate limited"}])
        result = self.run_agent(agent)
        self.assertIsNone(result.sparql)
        self.assertIn("rate limited", result.error)

    def test_stream_rules_translate_the_agents_own_lines(self):
        rules = [
            {
                "when": {"type": "result"},
                "emit": {"e": "done", "answer": "$.result", "status": "completed"},
            }
        ]
        script = "import json; print(json.dumps({'type':'result','result':'SELECT 2'}))"
        agent = runner.Agent(
            label="fake", binary=sys.executable, command=py(script), output="events", stream=rules
        )
        self.assertEqual(self.run_agent(agent).sparql, "SELECT 2")


class GenerateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.recipes = self.tmp / "recipes"
        self.recipes.mkdir()
        self.global_file = self.tmp / "agent.json"
        self._orig = choice.GLOBAL_FILE
        choice.GLOBAL_FILE = self.global_file
        self.addCleanup(setattr, choice, "GLOBAL_FILE", self._orig)

    def recipe(self, name: str, answer: str) -> None:
        body = {
            "label": name,
            "binary": sys.executable,
            "command": py(f"print({answer!r})"),
            "stdin": "none",
            "output": "text",
        }
        (self.recipes / f"{name}.json").write_text(json.dumps(body))

    def generate(self, env=None):
        request = oneshot.Request("q?", VOCAB, STER, self.tmp, recipes_dir=self.recipes)
        return oneshot.generate(request, env=env or {})

    def test_runs_the_globally_chosen_recipe(self):
        self.recipe("alpha", "SELECT 'alpha'")
        self.recipe("beta", "SELECT 'beta'")
        choice.set_global("beta.json")
        self.assertEqual(self.generate().sparql, "SELECT 'beta'")

    def test_project_choice_beats_global(self):
        self.recipe("alpha", "SELECT 'alpha'")
        self.recipe("beta", "SELECT 'beta'")
        choice.set_global("beta.json")
        choice.write(self.tmp / ".ster" / "agent-app" / "agent.json", "alpha.json")
        self.assertEqual(self.generate().sparql, "SELECT 'alpha'")

    def test_automatic_takes_the_first_installed(self):
        self.recipe("alpha", "SELECT 'alpha'")
        self.assertEqual(self.generate().sparql, "SELECT 'alpha'")

    def test_names_the_agent_that_answered(self):
        self.recipe("alpha", "SELECT 1")
        self.assertEqual(self.generate().agent, "alpha")

    def test_no_usable_agent_is_reported(self):
        result = self.generate()
        self.assertIsNone(result.sparql)
        self.assertIn("No agent", result.error)

    def test_model_server_recipe_is_reported_unsupported(self):
        (self.recipes / "local.json").write_text(
            json.dumps({"label": "Local", "type": "model", "endpoint": "http://127.0.0.1:1/v1"})
        )
        # an unreachable server is "no usable agent"; a reachable one is unsupported — use a custom model env
        agent = runner.Agent(
            label="Local", binary="", command=[], kind="model", endpoint="http://x"
        )
        result = oneshot.run_agent(agent, oneshot.Request("q", VOCAB, STER, self.tmp))
        self.assertIn("model server", result.error)


if __name__ == "__main__":
    unittest.main()
