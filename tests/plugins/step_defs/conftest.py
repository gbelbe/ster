"""The steps the scenarios of every brick share, and nothing of the tangled step conftest.

A step registers itself in the module that defines it, so the conftest takes them with a star import.
"""

from tests.support.steps_common import *  # noqa: F403  # steps and fixtures
