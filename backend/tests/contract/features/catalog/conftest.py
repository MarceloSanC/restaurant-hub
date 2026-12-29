"""As fixtures das leis de `ProductRepository` e de `MenuRepository`, por implementação.

A ramificação mora aqui, não no módulo de lei. O ramo `postgres` trunca no setup e falha alto
sem banco (ADR 2.3.0001).
"""

from dataclasses import dataclass
from typing import Final

import pytest

from restaurant_hub.features.catalog.adapters.out.postgres.menu_repository import (
    PostgresMenuRepository,
)
from restaurant_hub.features.catalog.adapters.out.postgres.product_repository import (
    PostgresProductRepository,
)
from restaurant_hub.features.catalog.application.ports.out.menu_repository import MenuRepository
from restaurant_hub.features.catalog.application.ports.out.product_repository import (
    ProductRepository,
)
from tests.conftest import truncar_tudo
from tests.fakes.features.catalog.in_memory_menu_repository import InMemoryMenuRepository
from tests.fakes.features.catalog.in_memory_product_repository import InMemoryProductRepository

PRODUCT_IMPLEMENTATIONS: Final = ("fake", "postgres")


@pytest.fixture(params=PRODUCT_IMPLEMENTATIONS)
def produtos(request: pytest.FixtureRequest) -> ProductRepository:
    """O repositório vazio, uma vez por implementação."""
    if request.param == "fake":
        return InMemoryProductRepository()
    engine = request.getfixturevalue("engine")
    truncar_tudo(engine)
    return PostgresProductRepository(engine)


@dataclass(frozen=True)
class Cardapio:
    """Os dois repositórios sobre a mesma base: o item de cardápio exige o produto."""

    products: ProductRepository
    menu: MenuRepository


@pytest.fixture(params=PRODUCT_IMPLEMENTATIONS)
def cardapio_vazio(request: pytest.FixtureRequest) -> Cardapio:
    """Sem nenhum produto, uma vez por implementação."""
    if request.param == "fake":
        fake = InMemoryProductRepository()
        return Cardapio(fake, InMemoryMenuRepository(fake))
    engine = request.getfixturevalue("engine")
    truncar_tudo(engine)
    return Cardapio(PostgresProductRepository(engine), PostgresMenuRepository(engine))
