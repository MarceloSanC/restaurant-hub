"""A venda gravada, por implementação: o fake e o Postgres (falha alto sem banco)."""

from collections.abc import Iterator

import pytest
from sqlalchemy import Engine

from restaurant_hub.features.pos.adapters.out.postgres.sales_day_repository import (
    PostgresSalesDayRepository,
)
from restaurant_hub.features.pos.application.ports.out.sales_day_repository import (
    SalesDayRepository,
)
from tests.conftest import truncar_tudo
from tests.fakes.features.pos.in_memory_sales_day_repository import InMemorySalesDayRepository

IMPLEMENTATIONS = ("fake", "postgres")


@pytest.fixture(params=IMPLEMENTATIONS)
def sales(request: pytest.FixtureRequest) -> Iterator[SalesDayRepository]:
    if request.param == "fake":
        yield InMemorySalesDayRepository()
        return
    engine: Engine = request.getfixturevalue("engine")
    truncar_tudo(engine)
    yield PostgresSalesDayRepository(engine)
