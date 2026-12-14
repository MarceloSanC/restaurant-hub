"""Use case: o diretório de restaurantes do `platform_admin` (issue #282, ADR 0.0.0029).

É a tela em que o admin escolhe onde agir como dono: todos os restaurantes, cada um
com as suas unidades, em ordem de nome (e id, para desempatar). Ação de
**plataforma**: exige `manage_platform`, que só o `platform_admin` detém, e uma
sessão de acesso como dono não o detém (age como `owner`).

Lê unidade por restaurante (`list_by_restaurant`): N+1 leituras, aceito para uma tela
de operador com dezenas de restaurantes. Uma leitura de todas as unidades entra quando
um consumidor medir o custo.
"""

from restaurant_hub.features.identity.application.dtos.commands import (
    ListPlatformRestaurantsCommand,
)
from restaurant_hub.features.identity.application.dtos.results import (
    PlatformRestaurantResult,
    to_platform_restaurant_result,
)
from restaurant_hub.features.identity.application.ports.out.action_authorizer import (
    ActionAuthorizer,
)
from restaurant_hub.features.identity.application.ports.out.restaurant_repository import (
    RestaurantRepository,
)
from restaurant_hub.features.identity.application.ports.out.unit_repository import (
    UnitRepository,
)
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    authorize_requirement,
)
from restaurant_hub.features.identity.domain.value_objects.permission import Permission


class ListPlatformRestaurantsUseCase:
    """Lista os restaurantes da plataforma com as suas unidades."""

    def __init__(
        self,
        restaurants: RestaurantRepository,
        units: UnitRepository,
        authorizer: ActionAuthorizer,
    ) -> None:
        self._restaurants = restaurants
        self._units = units
        self._authorizer = authorizer

    def execute(
        self, command: ListPlatformRestaurantsCommand
    ) -> tuple[PlatformRestaurantResult, ...]:
        """O diretório, em ordem de nome e id; as unidades de cada um também.

        Raises:
            PermissionDeniedError: o ator não detém `manage_platform` — todo papel de
                restaurante, e a sessão de acesso como dono.
        """
        authorize_requirement(
            self._authorizer,
            command.actor_id,
            frozenset({Permission.MANAGE_PLATFORM}),
            tenant_id=None,
            acting_tenant_id=command.acting_tenant_id,
        )

        restaurants = sorted(self._restaurants.list_all(), key=lambda r: (r.name, r.id))
        return tuple(
            to_platform_restaurant_result(
                restaurant,
                tuple(
                    sorted(
                        self._units.list_by_restaurant(restaurant.id),
                        key=lambda unit: (unit.name, unit.id),
                    )
                ),
            )
            for restaurant in restaurants
        )
