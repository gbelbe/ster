"""A question asked while ster is still loading its graph waits, visibly, and is answered once the graph is ready."""

from __future__ import annotations

import threading
import time
import unittest
from unittest import mock

from agent_app import runner, server
from helpers import FakeSter
from test_server import BridgeCase, custom

LOADING = {"ready": False, "seconds": 12, "estimate_seconds": 100, "percent": 12}


class WarmupProbe(unittest.TestCase):
    def setUp(self):
        self.ster = FakeSter()
        self.base = f"http://127.0.0.1:{self.ster.port}"

    def tearDown(self):
        self.ster.close()

    def test_a_loading_graph_reports_its_progress(self):
        self.ster.warmup = LOADING

        self.assertEqual(runner.check_warmup(self.base, {}), LOADING)

    def test_a_ready_graph_reports_ready(self):
        self.assertEqual(runner.check_warmup(self.base, {}), {"ready": True})

    def test_a_ster_that_cannot_say_reports_nothing(self):
        self.ster.close()

        self.assertIsNone(runner.check_warmup(self.base, {}))


class WaitReportsProgress(unittest.TestCase):
    def test_progress_is_reported_each_time_ster_is_asked_while_it_is_silent(self):
        answers = iter([None, None, {"fingerprint": "abc"}])
        seen = []
        with (
            mock.patch.object(server, "ster_graph", lambda force=False: next(answers)),
            mock.patch.object(server, "ster_warmup", lambda: LOADING),
            mock.patch.object(server.time, "sleep", lambda _s: None),
        ):
            graph = server.wait_until_answering(timeout=60, on_progress=seen.append)

        self.assertEqual(graph, {"fingerprint": "abc"})
        self.assertEqual(seen, [LOADING, LOADING])

    def test_a_graph_that_answers_at_once_reports_no_progress(self):
        seen = []
        with mock.patch.object(server, "ster_graph", lambda force=False: {"fingerprint": "abc"}):
            server.wait_until_answering(timeout=60, on_progress=seen.append)

        self.assertEqual(seen, [])

    def test_a_ster_that_cannot_report_progress_still_reports_that_it_is_waiting(self):
        answers = iter([None, {"fingerprint": "abc"}])
        seen = []
        with (
            mock.patch.object(server, "ster_graph", lambda force=False: next(answers)),
            mock.patch.object(server, "ster_warmup", lambda: None),
            mock.patch.object(server.time, "sleep", lambda _s: None),
        ):
            server.wait_until_answering(timeout=60, on_progress=seen.append)

        self.assertEqual(seen, [{"ready": False}])

    def test_the_wait_stops_when_asked_to(self):
        with (
            mock.patch.object(server, "ster_graph", lambda force=False: None),
            mock.patch.object(server, "ster_warmup", lambda: None),
            mock.patch.object(server.time, "sleep", lambda _s: None),
        ):
            self.assertIsNone(server.wait_until_answering(timeout=60, should_stop=lambda: True))

    def test_the_wait_is_five_minutes(self):
        self.assertEqual(server.LOADING_WAIT_S, 300)


class QueuedQuestion(BridgeCase):  # noqa: V102
    def start_loading(self):
        self.ster.warmup = dict(LOADING)
        bridge = self.start(custom("-c", "print('answered')"))
        return bridge

    def ready_after(self, seconds):
        def flip():
            time.sleep(seconds)
            self.ster.warmup = None

        threading.Thread(target=flip, daemon=True).start()

    def test_the_question_is_accepted_at_once_and_waits_for_the_graph(self):
        bridge = self.start_loading()
        self.ready_after(1.5)

        status, r = bridge.ask("how many?")
        events = bridge.events(r["turn_id"])

        self.assertEqual(status, 200)
        waiting = [e for e in events if e["e"] == "waiting"]
        self.assertTrue(waiting)
        self.assertEqual(waiting[0]["percent"], 12)
        self.assertEqual(waiting[0]["estimate_seconds"], 100)
        self.assertEqual(events[-1]["e"], "done")
        self.assertEqual(events[-1]["status"], "completed")

    def test_the_agent_is_started_only_after_the_graph_is_ready(self):
        bridge = self.start_loading()
        self.ready_after(1.5)

        _, r = bridge.ask("q")
        events = bridge.events(r["turn_id"])

        kinds = [e["e"] for e in events]
        self.assertLess(
            kinds.index("waiting"), max(i for i, k in enumerate(kinds) if k != "waiting")
        )
        self.assertEqual(kinds[0], "turn_start")
        self.assertGreater(kinds.index("graph_ready"), kinds.index("waiting"))

    def test_the_turn_records_the_graph_it_was_answered_on(self):
        bridge = self.start_loading()
        self.ready_after(1.5)

        _, r = bridge.ask("q")
        bridge.events(r["turn_id"])
        _, conv = bridge.json(f"/api/conversations/{r['conversation_id']}")

        self.assertEqual(conv["turns"][0]["graph"], self.ster.fingerprint)

    def test_a_graph_that_answers_on_the_first_look_is_not_announced_as_ready(self):
        # ster listened but the first look found no graph; nothing was queued, so there is no wait to end
        bridge = self.start(custom("-c", "print('answered')"))
        with mock.patch.object(
            server, "ster_state", lambda force=False: {"state": "up", "graph": None}
        ):
            _, r = bridge.ask("q")
            events = bridge.events(r["turn_id"])

        self.assertFalse([e for e in events if e["e"] in ("waiting", "graph_ready")])

    def test_a_ready_graph_is_not_delayed(self):
        bridge = self.start(custom("-c", "print('answered')"))

        _, r = bridge.ask("q")
        events = bridge.events(r["turn_id"])

        self.assertFalse([e for e in events if e["e"] == "waiting"])

    def test_waiting_too_long_ends_the_turn_with_a_plain_message(self):
        bridge = self.start_loading()
        with mock.patch.object(server, "LOADING_WAIT_S", 0.5):
            _, r = bridge.ask("q")
            events = bridge.events(r["turn_id"])

        done = events[-1]
        self.assertEqual(done["status"], "error")
        self.assertEqual(done["error_code"], "err.graph_loading")
        self.assertIn("loading", done["error"])

    def test_the_agent_never_runs_when_the_wait_runs_out(self):
        marker = self.scripts / "ran"
        agent = custom("-c", f"open({str(marker)!r}, 'w').close()")
        self.ster.warmup = dict(LOADING)
        bridge = self.start(agent)
        with mock.patch.object(server, "LOADING_WAIT_S", 0.5):
            _, r = bridge.ask("q")
            bridge.events(r["turn_id"])

        self.assertFalse(marker.exists())

    def test_a_waiting_question_can_be_cancelled(self):
        bridge = self.start_loading()

        _, r = bridge.ask("q")
        time.sleep(0.5)
        _, cancelled = bridge.json(f"/api/runs/{r['turn_id']}/cancel", {})
        events = bridge.events(r["turn_id"])

        self.assertTrue(cancelled["cancelled"])
        self.assertEqual(events[-1]["status"], "cancelled")


if __name__ == "__main__":
    unittest.main()
