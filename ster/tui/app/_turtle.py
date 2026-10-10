"""The loading screen's walking turtle: its feet step with every tick and it crosses the screen as the load progresses."""

from __future__ import annotations

from typing import Final

_BODY: Final = (
    r"                    __   ",
    r"         .,-;-;-,. /'_\  ",
    r"       _/_/_/_|_\_\) /   ",
    r"     '-<_><_><_><_>=/\   ",
    r"       `/_/====/_/-'\_\ ",
)
# Four poses of the feet: the back foot steps, both rest, then the two front feet step together.
_FEET: Final = (
    r'        ""     ""    ""  ',
    r'         ""    ""    ""  ',
    r'        ""     ""    ""  ',
    r'        ""      ""    "" ',
)
TRACK: Final = 24  # columns the turtle crosses between 0% and 100%
_WIDTH: Final = len(_BODY[0]) + TRACK  # the art's lines are all this long


def walking_turtle(frame: int, percent: int) -> str:
    """The turtle in pose *frame*, *percent* of the way along its track.

    Every line has the same width whatever the percentage, so a centred block does not shift as it walks.
    """
    steps = min(max(percent, 0), 100) * TRACK // 100
    feet = _FEET[frame % len(_FEET)]
    return "\n".join((" " * steps + line).ljust(_WIDTH) for line in (*_BODY, feet))
