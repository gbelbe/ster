"""The walking turtle on the loading screen."""

from __future__ import annotations

import pytest

from ster.tui.app._turtle import TRACK, walking_turtle

POSES = 4
HALF = 50


def _lines(frame: int, percent: int) -> list[str]:
    return walking_turtle(frame, percent).splitlines()


def test_the_feet_step_between_frames():
    legs = {_lines(frame, 0)[-1] for frame in range(POSES)}
    assert len(legs) == 3  # noqa: PLR2004 - front pair steps, both rest, back pair steps


def test_every_foot_steps_in_some_pose():
    def columns(frame: int) -> list[int]:
        feet = _lines(frame, 0)[-1]
        return [i for i in range(len(feet)) if feet[i] == '"' and feet[i - 1] != '"']

    positions = [columns(frame) for frame in range(POSES)]
    assert all(len({pose[foot] for pose in positions}) > 1 for foot in range(3))


def test_the_pose_repeats_after_a_full_cycle():
    assert walking_turtle(0, HALF) == walking_turtle(POSES, HALF)


def test_every_line_has_the_same_width_wherever_the_turtle_is():
    widths = {len(line) for percent in (0, HALF, 100) for line in _lines(1, percent)}
    assert len(widths) == 1


def test_the_turtle_moves_right_as_the_load_progresses():
    def indent(percent: int) -> int:
        line = _lines(0, percent)[3]
        return len(line) - len(line.lstrip())

    assert indent(100) - indent(0) == TRACK
    assert indent(0) < indent(HALF) < indent(100)


@pytest.mark.parametrize("percent", [-20, 250])
def test_a_percentage_outside_the_range_stays_on_the_track(percent):
    assert walking_turtle(0, percent) in {walking_turtle(0, 0), walking_turtle(0, 100)}
