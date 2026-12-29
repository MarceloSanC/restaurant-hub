"""Use case: ler nome e número de unidades dos restaurantes, para outro bounded context.

Nasce na Stage 13.2 para a fachada (ADR 13.2.0001): billing cobra por unidade, e o restaurante
e as unidades são de identity. Só leitura, sem ordem prometida. Restaurante desconhecido é a
tupla vazia, não erro: quem traduz a ausência é o consumidor.

Não autoriza e não recebe ator: só a fachada o chama, e é exclusão nomeada do inventário do ADR
0.0.0020. Conta as unidades com uma leitura por restaurante, como `ListPlatformRestaurantsUseCase`
e pela mesma razão: dezenas de restaurantes, numa tela de operador.
"""

from restaurant_hub.features.identity.application.dtos.commands import (
    ReadRestaurantDirectoryCommand,
)
from restaurant_hub.features.identity.application.dtos.results import RestaurantSizeResult
from restaurant_hub.features.identity.application.ports.out.restaurant_repository import (
    RestaurantRepository,
)
from restaurant_hub.features.identity.application.ports.out.unit_repository import (
    UnitRepository,
)
from restaurant_hub.features.identity.domain.entities.restaurant import Restaurant
from restaurant_hub.features.identity.domain.value_objects.identifiers import RestaurantId


class ReadRestaurantDirectoryUseCase:
    """Devolve o restaurante pedido, ou todos."""

    def __init__(self, restaurants: RestaurantRepository, units: UnitRepository) -> None:
        self._restaurants = restaurants
        self._units = units

    def execute(self, command: ReadRestaurantDirectoryCommand) -> tuple[RestaurantSizeResult, ...]:
        """Lê o diretório; a falha do repositório sobe como é."""
        return tuple(
            RestaurantSizeResult(
                id=restaurant.id,
                name=restaurant.name,
                unit_count=len(self._units.list_by_restaurant(restaurant.id)),
            )
            for restaurant in self._selected(command.restaurant_id)
        )

    def _selected(self, restaurant_id: RestaurantId | None) -> tuple[Restaurant, ...]:
        if restaurant_id is None:
            return self._restaurants.list_all()
        restaurant = self._restaurants.find_by_id(restaurant_id)
        return () if restaurant is None else (restaurant,)
