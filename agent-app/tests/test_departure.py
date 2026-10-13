"""A page that ster started quits when ster has been gone for a while, never in the middle of an answer."""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from agent_app import cli
from agent_app.departure import Departure

GRACE = 60.0


class WhenToQuit(unittest.TestCase):  # noqa: V102
    def setUp(self):
        self.gone = Departure(GRACE)

    def test_a_ster_that_answers_keeps_the_page(self):
        self.assertFalse(self.gone.should_quit(True, False, 1000.0))

    def test_a_ster_gone_for_less_than_the_grace_keeps_the_page(self):
        self.gone.should_quit(False, False, 0.0)
        self.assertFalse(self.gone.should_quit(False, False, GRACE - 1))

    def test_a_ster_gone_for_the_grace_closes_the_page(self):
        self.gone.should_quit(False, False, 0.0)
        self.assertTrue(self.gone.should_quit(False, False, GRACE))

    def test_a_ster_back_in_time_starts_the_wait_again(self):
        self.gone.should_quit(False, False, 0.0)
        self.gone.should_quit(True, False, GRACE - 1)
        self.assertFalse(self.gone.should_quit(False, False, GRACE + 5))

    def test_an_answer_in_progress_is_never_cut_off(self):
        self.gone.should_quit(False, False, 0.0)
        self.assertFalse(self.gone.should_quit(False, True, GRACE * 10))

    def test_the_wait_starts_when_the_answer_ends(self):
        self.gone.should_quit(False, True, 0.0)
        self.assertFalse(self.gone.should_quit(False, False, GRACE * 10))


class Watching(unittest.TestCase):  # noqa: V102
    def run_watch(self, ups, runs=()):
        """Drive quit_with_ster with a fake clock; returns the web server it asked to stop and the time it took."""
        web = SimpleNamespace(should_exit=False)
        state = {"now": 0.0, "calls": 0}
        answers = iter(ups)
        page = SimpleNamespace(
            RUNS={str(i): SimpleNamespace(finished=done) for i, done in enumerate(runs)},
            ster_up=lambda: next(answers),
        )

        def sleep(seconds):
            state["now"] += seconds
            state["calls"] += 1
            self.assertLess(state["calls"], 100)  # it must stop on its own

        cli.quit_with_ster(page, web, Departure(GRACE), sleep=sleep, clock=lambda: state["now"])
        return web, state["now"]

    def test_it_stops_the_web_server_once_ster_has_been_gone_for_the_grace(self):
        web, elapsed = self.run_watch([True, True] + [False] * 100)
        self.assertTrue(web.should_exit)
        self.assertGreaterEqual(elapsed, GRACE)

    def test_a_run_in_progress_holds_it_back_until_it_ends(self):
        page_runs = SimpleNamespace(finished=False)
        web = SimpleNamespace(should_exit=False)
        state = {"now": 0.0}

        def sleep(seconds):
            state["now"] += seconds
            if state["now"] > GRACE * 3:
                page_runs.finished = True
            self.assertLess(state["now"], GRACE * 20)

        page = SimpleNamespace(RUNS={"a": page_runs}, ster_up=lambda: False)
        cli.quit_with_ster(page, web, Departure(GRACE), sleep=sleep, clock=lambda: state["now"])
        self.assertTrue(web.should_exit)
        self.assertGreater(state["now"], GRACE * 3)


if __name__ == "__main__":
    unittest.main()
