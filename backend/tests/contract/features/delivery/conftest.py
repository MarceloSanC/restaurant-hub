"""Fixtures das leis de delivery, por implementação: o fake e o Postgres.

A entrega referencia o entregador, então a fixture entrega o par sobre a mesma persistência. O
ramo `postgres` trunca no setup e falha alto sem banco (ADR 2.3.0001).
"""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from sqlalchemy import Engine

from restaurant_hub.features.delivery.adapters.out.postgres.courier_repository import (
    PostgresCourierRepository,
)
from restaurant_hub.features.delivery.adapters.out.postgres.delivery_repository import (
    PostgresDeliveryRepository,
)
from restaurant_hub.features.delivery.application.ports.out.courier_repository import (
    CourierRepository,
)
from restaurant_hub.features.delivery.application.ports.out.delivery_repository import (
    DeliveryRepository,
)
from tests.conftest import truncar_tudo
from tests.fakes.features.delivery.in_memory_courier_repository import InMemoryCourierRepository
from tests.fakes.features.delivery.in_memory_delivery_repository import (
    InMemoryDeliveryRepository,
)

IMPLEMENTATIONS = ("fake", "postgres")


@dataclass(frozen=True)
class World:
    """Entregadores e entregas sobre a mesma persistência."""

    couriers: CourierRepository
    deliveries: DeliveryRepository


@pytest.fixture(params=IMPLEMENTATIONS)
def world(request: pytest.FixtureRequest) -> Iterator[World]:
    if request.param == "fake":
        yield World(InMemoryCourierRepository(), InMemoryDeliveryRepository())
        return
    if request.param == "postgres":
        engine: Engine = request.getfixturevalue("engine")
        truncar_tudo(engine)
        yield World(PostgresCourierRepository(engine), PostgresDeliveryRepository(engine))
        return
    raise AssertionError(f"implementação desconhecida: {request.param!r}")
