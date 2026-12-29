"""Use case: quais das contas pedidas ainda alcançam a unidade, e o e-mail delas.

Nasce na Stage 9.7 para a fachada (ADR 9.7.0001 §4): inventory guarda quem pediu o aviso de
estoque de uma unidade, e quem pediu pode ter mudado de papel, saído da unidade ou sido desativado
desde então. As regras são as da entidade `User` (`is_active`, `has_permission`, `can_view_unit`),
as mesmas de `AuthorizeActionUseCase`; aqui a resposta é uma lista, e não uma recusa.

**O endereço é (tenant, unidade)**: unidade desconhecida ou de outro tenant é `None`, como em
`GetUnitTimezoneUseCase`. Conta que não pode receber é omitida sem dizer por quê.

Não autoriza e não recebe ator: só a fachada o chama, e é exclusão nomeada do inventário do ADR
0.0.0020. Quem chama pela fachada responde pela autorização do seu lado.
"""

from restaurant_hub.features.identity.application.dtos.commands import ReadUnitAudienceCommand
from restaurant_hub.features.identity.application.dtos.results import UnitAudienceResult
from restaurant_hub.features.identity.application.ports.out.unit_repository import (
    UnitRepository,
)
from restaurant_hub.features.identity.application.ports.out.user_repository import (
    UserRepository,
)
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.features.identity.domain.value_objects.identifiers import UserId


class ReadUnitAudienceUseCase:
    """Devolve o nome da unidade e o e-mail das contas pedidas que a alcançam."""

    def __init__(self, users: UserRepository, units: UnitRepository) -> None:
        self._users = users
        self._units = units

    def execute(self, command: ReadUnitAudienceCommand) -> UnitAudienceResult | None:
        """Lê a unidade e as contas; a falha do repositório sobe como é."""
        unit = self._units.find_by_id(command.unit_id)
        if unit is None or unit.tenant_id != command.tenant_id:
            return None
        emails: dict[UserId, Email] = {}
        for user_id in sorted(command.user_ids):
            user = self._users.find_by_id(user_id)
            if (
                user is not None
                and user.is_active
                and user.tenant_id == command.tenant_id
                and user.has_permission(command.permission)
                and user.can_view_unit(unit, self._users.list_memberships(user.id))
            ):
                emails[user.id] = user.email
        return UnitAudienceResult(unit_name=unit.name, emails=emails)
