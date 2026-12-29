"""Fixtures das leis de delivery, por implementação: o fake e o Postgres.

A entrega referencia o entregador, e a saída, os dois; a fixture entrega todos sobre a mesma
persistência. O ramo `postgres` trunca no setup e falha alto sem banco (ADR 2.3.0001).
"""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from sqlalchemy import Engine

from restaurant_hub.features.delivery.adapters.out.postgres.courier_link_repository import (
    PostgresCourierLinkRepository,
)
from restaurant_hub.features.delivery.adapters.out.postgres.courier_repository import (
    PostgresCourierRepository,
)
from restaurant_hub.features.delivery.adapters.out.postgres.delivery_repository import (
    PostgresDeliveryRepository,
)
from restaurant_hub.features.delivery.adapters.out.postgres.delivery_run_repository import (
    PostgresDeliveryRunRepository,
)
from restaurant_hub.features.delivery.adapters.out.postgres.pos_order_repository import (
    PostgresPosOrderRepository,
)
from restaurant_hub.features.delivery.application.ports.out.courier_link_repository import (
    CourierLinkRepository,
)
from restaurant_hub.features.delivery.application.ports.out.courier_repository import (
    CourierRepository,
)
from restaurant_hub.features.delivery.application.ports.out.delivery_repository import (
    DeliveryRepository,
)
from restaurant_hub.features.delivery.application.ports.out.delivery_run_repository import (
    DeliveryRunRepository,
)
from restaurant_hub.features.delivery.application.ports.out.pos_order_repository import (
    PosOrderRepository,
)
from tests.conftest import truncar_tudo
from tests.fakes.features.delivery.in_memory_courier_link_repository import (
    InMemoryCourierLinkRepository,
)
from tests.fakes.features.delivery.in_memory_courier_repository import InMemoryCourierRepository
from tests.fakes.features.delivery.in_memory_delivery_repository import (
    InMemoryDeliveryRepository,
)
from tests.fakes.features.delivery.in_memory_delivery_run_repository import (
    InMemoryDeliveryRunRepository,
)
from tests.fakes.features.delivery.in_memory_pos_order_repository import (
    InMemoryPosOrderRepository,
)

IMPLEMENTATIONS = ("fake", "postgres")


@dataclass(frozen=True)
class World:
    """Entregadores, entregas, saídas e links sobre a mesma persistência."""

    couriers: CourierRepository
    deliveries: DeliveryRepository
    runs: DeliveryRunRepository
    links: CourierLinkRepository
    pos_orders: PosOrderRepository


@pytest.fixture(params=IMPLEMENTATIONS)
def world(request: pytest.FixtureRequest) -> Iterator[World]:
    if request.param == "fake":
        deliveries = InMemoryDeliveryRepository()
        runs = InMemoryDeliveryRunRepository(deliveries)
        yield World(
            InMemoryCourierRepository(),
            deliveries,
            runs,
            InMemoryCourierLinkRepository(),
            InMemoryPosOrderRepository(deliveries, runs),
        )
        return
    if request.param == "postgres":
        engine: Engine = request.getfixturevalue("engine")
        truncar_tudo(engine)
        yield World(
            PostgresCourierRepository(engine),
            PostgresDeliveryRepository(engine),
            PostgresDeliveryRunRepository(engine),
            PostgresCourierLinkRepository(engine),
            PostgresPosOrderRepository(engine),
        )
        return
    raise AssertionError(f"implementação desconhecida: {request.param!r}")
