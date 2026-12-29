"""Fixtures das leis dos três repositórios de timeclock: o fake e o Postgres.

Pasta própria: a `world` das leis de `TimeRecordSource`, um nível acima, não toca o banco. O
ramo `postgres` trunca no setup e falha alto sem banco (ADR 2.3.0001).
"""

import pytest
from sqlalchemy import Engine

from restaurant_hub.features.timeclock.adapters.out.postgres.clock_person_link_repository import (
    PostgresClockPersonLinkRepository,
)
from restaurant_hub.features.timeclock.adapters.out.postgres.time_record_repository import (
    PostgresTimeRecordRepository,
)
from restaurant_hub.features.timeclock.adapters.out.postgres.tolerance_config_repository import (
    PostgresToleranceConfigRepository,
)
from restaurant_hub.features.timeclock.application.ports.out.clock_person_link_repository import (
    ClockPersonLinkRepository,
)
from restaurant_hub.features.timeclock.application.ports.out.time_record_repository import (
    TimeRecordRepository,
)
from restaurant_hub.features.timeclock.application.ports.out.tolerance_config_repository import (
    ToleranceConfigRepository,
)
from tests.conftest import truncar_tudo
from tests.fakes.features.timeclock.in_memory_clock_person_link_repository import (
    InMemoryClockPersonLinkRepository,
)
from tests.fakes.features.timeclock.in_memory_time_record_repository import (
    InMemoryTimeRecordRepository,
)
from tests.fakes.features.timeclock.in_memory_tolerance_config_repository import (
    InMemoryToleranceConfigRepository,
)


@pytest.fixture(params=("fake", "postgres"))
def database(request: pytest.FixtureRequest) -> Engine | None:
    """O engine limpo, ou `None` para o fake."""
    if request.param == "fake":
        return None
    engine: Engine = request.getfixturevalue("engine")
    truncar_tudo(engine)
    return engine


@pytest.fixture
def records(database: Engine | None) -> TimeRecordRepository:
    if database is None:
        return InMemoryTimeRecordRepository()
    return PostgresTimeRecordRepository(database)


@pytest.fixture
def links(database: Engine | None) -> ClockPersonLinkRepository:
    if database is None:
        return InMemoryClockPersonLinkRepository()
    return PostgresClockPersonLinkRepository(database)


@pytest.fixture
def config(database: Engine | None) -> ToleranceConfigRepository:
    if database is None:
        return InMemoryToleranceConfigRepository()
    return PostgresToleranceConfigRepository(database)
