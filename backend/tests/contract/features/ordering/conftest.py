"""Fixtures das leis de ordering, por implementação: o fake e o Postgres.

Os três ports partilham o mesmo mundo (o pedido referencia o atendimento, e ele a mesa), então a
fixture entrega os três. O ramo `postgres` trunca no setup e falha alto sem banco (ADR 2.3.0001).
"""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from sqlalchemy import Engine

from restaurant_hub.features.ordering.adapters.out.postgres.dining_table_repository import (
    PostgresDiningTableRepository,
)
from restaurant_hub.features.ordering.adapters.out.postgres.order_repository import (
    PostgresOrderRepository,
)
from restaurant_hub.features.ordering.adapters.out.postgres.table_service_repository import (
    PostgresTableServiceRepository,
)
from restaurant_hub.features.ordering.application.ports.out.dining_table_repository import (
    DiningTableRepository,
)
from restaurant_hub.features.ordering.application.ports.out.order_repository import OrderRepository
from restaurant_hub.features.ordering.application.ports.out.table_service_repository import (
    TableServiceRepository,
)
from tests.conftest import truncar_tudo
from tests.fakes.features.ordering.in_memory_dining_table_repository import (
    InMemoryDiningTableRepository,
)
from tests.fakes.features.ordering.in_memory_order_repository import InMemoryOrderRepository
from tests.fakes.features.ordering.in_memory_store import InMemoryStore
from tests.fakes.features.ordering.in_memory_table_service_repository import (
    InMemoryTableServiceRepository,
)

IMPLEMENTATIONS = ("fake", "postgres")


@dataclass(frozen=True)
class World:
    """As mesas, os atendimentos e os pedidos sobre a mesma persistência."""

    tables: DiningTableRepository
    services: TableServiceRepository
    orders: OrderRepository


def postgres_world(engine: Engine) -> World:
    """Os três adapters sobre um engine."""
    return World(
        PostgresDiningTableRepository(engine),
        PostgresTableServiceRepository(engine),
        PostgresOrderRepository(engine),
    )


@pytest.fixture(params=IMPLEMENTATIONS)
def world(request: pytest.FixtureRequest) -> Iterator[World]:
    if request.param == "fake":
        store = InMemoryStore()
        yield World(
            InMemoryDiningTableRepository(store),
            InMemoryTableServiceRepository(store),
            InMemoryOrderRepository(store),
        )
        return
    if request.param == "postgres":
        engine: Engine = request.getfixturevalue("engine")
        truncar_tudo(engine)
        yield postgres_world(engine)
        return
    raise AssertionError(f"implementação desconhecida: {request.param!r}")
