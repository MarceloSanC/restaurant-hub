"""`LocalRestaurantDirectory` sobre a fachada real de identity (L-RD1 a L-RD3)."""

import pytest

from restaurant_hub.features.billing.adapters.out.identity.local_restaurant_directory import (
    LocalRestaurantDirectory,
)
from restaurant_hub.features.billing.application.ports.out.restaurant_directory import (
    RestaurantDirectory,
    RestaurantEntry,
)
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.identity.application.facade import IdentityRestaurantFacade
from restaurant_hub.features.identity.application.use_cases.read_restaurant_directory import (
    ReadRestaurantDirectoryUseCase,
)
from restaurant_hub.features.identity.domain.entities.restaurant import Restaurant
from restaurant_hub.features.identity.domain.entities.unit import Unit
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UnitId,
)
from tests.fakes.features.identity.in_memory_restaurant_repository import (
    InMemoryRestaurantRepository,
)
from tests.fakes.features.identity.in_memory_unit_repository import InMemoryUnitRepository

pytestmark = pytest.mark.unit


def test_l_rd2_l_rd3_todos_por_nome_e_id_e_o_desconhecido_e_none() -> None:
    restaurants, units = InMemoryRestaurantRepository(), InMemoryUnitRepository()
    for restaurant_id, name in (("t3", "Bistrô"), ("t1", "Cantina"), ("t2", "Bistrô")):
        restaurants.add(Restaurant(id=RestaurantId(restaurant_id), name=name))
    units.add(Unit(id=UnitId("u1"), restaurant_id=RestaurantId("t1"), name="Centro"))
    facade = IdentityRestaurantFacade(ReadRestaurantDirectoryUseCase(restaurants, units))
    directory: RestaurantDirectory = LocalRestaurantDirectory(facade)

    cantina = RestaurantEntry(TenantId("t1"), "Cantina", 1)
    assert directory.list_restaurants() == (
        RestaurantEntry(TenantId("t2"), "Bistrô", 0),
        RestaurantEntry(TenantId("t3"), "Bistrô", 0),
        cantina,
    )
    assert directory.find_restaurant(TenantId("t1")) == cantina
    assert directory.find_restaurant(TenantId("nada")) is None
