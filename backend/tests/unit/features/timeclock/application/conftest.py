"""Um mundo novo por teste."""

import pytest

from tests.unit.features.timeclock.application.support import World


@pytest.fixture
def world() -> World:
    return World()
