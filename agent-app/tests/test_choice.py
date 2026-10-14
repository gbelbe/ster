"""choice.py: which agent answers — the project's pick, else the global default, else the environment's."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agent_app import choice


class ChoiceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.project = self.tmp / "project" / "agent.json"
        self.global_file = self.tmp / "config" / "agent.json"
        patcher = mock.patch.object(choice, "GLOBAL_FILE", self.global_file)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _write(self, path: Path, name: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"agent": name}))

    def test_project_choice_wins_over_global(self):
        self._write(self.project, "claude-code.json")
        self._write(self.global_file, "opencode.json")
        self.assertEqual(choice.resolve(self.project, "ollama.json"), "claude-code.json")

    def test_global_choice_used_when_no_project_choice(self):
        self._write(self.global_file, "opencode.json")
        self.assertEqual(choice.resolve(self.project, "ollama.json"), "opencode.json")

    def test_env_default_used_when_no_file(self):
        self.assertEqual(choice.resolve(self.project, "ollama.json"), "ollama.json")

    def test_nothing_anywhere_is_none(self):
        self.assertIsNone(choice.resolve(self.project, None))

    def test_no_project_file_given_still_reads_global(self):
        self._write(self.global_file, "opencode.json")
        self.assertEqual(choice.resolve(None, None), "opencode.json")

    def test_corrupt_files_fall_back(self):
        for path in (self.project, self.global_file):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("{not json")
        self.assertEqual(choice.resolve(self.project, "ollama.json"), "ollama.json")

    def test_wrongly_shaped_file_falls_back(self):
        self.global_file.parent.mkdir(parents=True)
        self.global_file.write_text(json.dumps(["opencode.json"]))
        self.assertIsNone(choice.resolve(None, None))

    def test_set_global_choice_writes_file_and_creates_directory(self):
        choice.set_global("opencode.json")
        self.assertEqual(json.loads(self.global_file.read_text()), {"agent": "opencode.json"})
        self.assertEqual(choice.global_choice(), "opencode.json")

    def test_clearing_the_global_choice_means_automatic(self):
        choice.set_global("opencode.json")
        choice.set_global(None)
        self.assertIsNone(choice.global_choice())

    def test_clearing_when_there_is_no_file_is_fine(self):
        choice.set_global(None)
        self.assertIsNone(choice.global_choice())

    def test_write_project_choice(self):
        choice.write(self.project, "claude-code.json")
        self.assertEqual(choice.read(self.project), "claude-code.json")


if __name__ == "__main__":
    unittest.main()
