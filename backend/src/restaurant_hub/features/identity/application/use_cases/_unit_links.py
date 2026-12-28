"""Resolver e vincular as unidades pedidas para um usuário — uma cópia só.

Quem cria a conta (`create_user`, `invite_user`, `provision_account`) e quem edita o
acesso dela (`update_user_access`, issue #328) gravam o mesmo vínculo pela mesma regra.
"""

from collections.abc import Sequence

from restaurant_hub.features.identity.application.errors import UnitNotFoundError
from restaurant_hub.features.identity.application.ports.out.unit_repository import (
    UnitRepository,
)
from restaurant_hub.features.identity.domain.entities.user import User
from restaurant_hub.features.identity.domain.value_objects.identifiers import UnitId
from restaurant_hub.features.identity.domain.value_objects.unit_membership import (
    UnitMembership,
)


def link_units(
    user: User, unit_ids: Sequence[UnitId], units: UnitRepository
) -> tuple[UnitMembership, ...]:
    """Resolve e vincula as unidades, deduplicando ids repetidos.

    Vínculo é relação, não multiconjunto: `unit_ids` repetido geraria dois
    `UnitMembership` idênticos e conflito de chave primária. `dict.fromkeys`
    deduplica **preservando a ordem** — `set` não preserva, e a ordem dos vínculos é
    observável no result.

    O isolamento de tenant não é reimplementado aqui: `User.link_to_unit` já levanta
    `CrossTenantError`, e duplicar a regra criaria duas fontes de verdade.

    Raises:
        UnitNotFoundError: alguma unidade não existe.
        CrossTenantError: a unidade é de outro tenant.
    """
    memberships: list[UnitMembership] = []
    for unit_id in dict.fromkeys(unit_ids):
        unit = units.find_by_id(unit_id)
        if unit is None:
            raise UnitNotFoundError(unit_id)
        memberships.append(user.link_to_unit(unit))
    return tuple(memberships)
