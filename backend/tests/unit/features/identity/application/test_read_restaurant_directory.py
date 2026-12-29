"""O diretório de restaurantes para outro BC, do use case à fachada (ADR 13.2.0001)."""

import pytest

from restaurant_hub.features.identity.application.facade import (
    IdentityRestaurantFacade,
    RestaurantSize,
)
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

_A = RestaurantSize("rest-a", "Cantina", 2)
_B = RestaurantSize("rest-b", "Bistrô", 1)
_SEM_UNIDADE = RestaurantSize("rest-c", "Novo", 0)


@pytest.fixture
def fachada() -> IdentityRestaurantFacade:
    restaurants, units = InMemoryRestaurantRepository(), InMemoryUnitRepository()
    for esperado in (_A, _B, _SEM_UNIDADE):
        dono = RestaurantId(esperado.restaurant_id)
        restaurants.add(Restaurant(id=dono, name=esperado.name))
        for n in range(esperado.unit_count):
            units.add(Unit(id=UnitId(f"{dono}-{n}"), restaurant_id=dono, name=f"Unidade {n}"))
    return IdentityRestaurantFacade(ReadRestaurantDirectoryUseCase(restaurants, units))


@pytest.mark.parametrize("esperado", [_A, _B, _SEM_UNIDADE])
def test_um_restaurante_com_as_unidades_dele(
    fachada: IdentityRestaurantFacade, esperado: RestaurantSize
) -> None:
    assert fachada.restaurant(esperado.restaurant_id) == esperado


def test_todos_os_restaurantes(fachada: IdentityRestaurantFacade) -> None:
    assert set(fachada.restaurants()) == {_A, _B, _SEM_UNIDADE}


def test_restaurante_desconhecido_e_none(fachada: IdentityRestaurantFacade) -> None:
    assert fachada.restaurant("nunca-existiu") is None


def test_a_falha_do_repositorio_sobe_como_e() -> None:
    class _Quebrado(InMemoryRestaurantRepository):
        def list_all(self) -> tuple[Restaurant, ...]:
            raise RuntimeError("banco fora")

    use_case = ReadRestaurantDirectoryUseCase(_Quebrado(), InMemoryUnitRepository())
    with pytest.raises(RuntimeError, match="banco fora"):
        IdentityRestaurantFacade(use_case).restaurants()
