"""Use case: o dono altera o nome e o fuso de uma unidade já criada (issues #236 e #451).

O fuso é configuração da unidade (ADR 4.1.0005): uma unidade criada com o fuso errado, ou
anterior à migration `0007` e fora de Brasília, se corrige por aqui, e não por SQL manual, que
passaria por fora da conferência da chave. O nome se corrige pelo mesmo caminho.

**Autoriza antes de qualquer outra instrução** (ADR 0.0.0020 §Decision 3): o ator precisa de
`manage_tenant` no restaurante do command **e** alcance sobre a unidade do command. Com a unidade no
pedido, o `AuthorizeActionUseCase` confere o par (restaurante, unidade): unidade de outro tenant, ou
inexistente, é a mesma recusa 403 de corpo constante (ADR 2.4.0001 §5), e um `owner` de outro tenant
é negado antes de qualquer leitura. A borda HTTP autoriza o mesmo requisito antes.

**A entidade confere os dois valores antes da primeira escrita**: nome inválido ou chave fora da
base IANA não gravam nada. As escritas são uma por campo, na mesma unidade de trabalho: quem troca
só o nome não toca no fuso.

**Fora daqui:** o efeito da troca de fuso sobre escalas já gravadas. As faixas são horário de parede
(ADR 4.4.0001) e não mudam; se pedirem regra própria, é de scheduling.
"""

from restaurant_hub.features.identity.application.dtos.commands import (
    UpdateUnitCommand,
)
from restaurant_hub.features.identity.application.dtos.results import (
    UnitResult,
    to_unit_result,
)
from restaurant_hub.features.identity.application.errors import UnitNotFoundError
from restaurant_hub.features.identity.application.ports.out.action_authorizer import (
    ActionAuthorizer,
)
from restaurant_hub.features.identity.application.ports.out.unit_of_work import UnitOfWork
from restaurant_hub.features.identity.application.ports.out.unit_repository import (
    UnitRepository,
)
from restaurant_hub.features.identity.application.use_cases.authorize_action import (
    authorize_requirement,
)
from restaurant_hub.features.identity.domain.value_objects.permission import Permission


class UpdateUnitUseCase:
    """Troca o nome, o fuso ou os dois de uma unidade do restaurante do command."""

    def __init__(
        self, units: UnitRepository, unit_of_work: UnitOfWork, authorizer: ActionAuthorizer
    ) -> None:
        self._units = units
        self._unit_of_work = unit_of_work
        self._authorizer = authorizer

    def execute(self, command: UpdateUnitCommand) -> UnitResult:
        """Altera o que o command traz e devolve a unidade como ficou.

        Raises:
            InvalidAccessTokenError, PermissionDeniedError, TenantScopeRequiredError,
                TenantNotVisibleError, UnitNotVisibleError: o ator não detém
                `manage_tenant` no restaurante do command, ou a unidade não é dele.
            InvalidNameError, InvalidTimezoneError: nome inválido ou fuso fora das chaves IANA;
                nada é gravado.
            UnitNotFoundError: a unidade sumiu do restaurante entre a autorização
                e a escrita.
        """
        authorize_requirement(
            self._authorizer,
            command.actor_id,
            frozenset({Permission.MANAGE_TENANT}),
            tenant_id=command.restaurant_id,
            unit_ids=(command.unit_id,),
            acting_tenant_id=command.acting_tenant_id,
        )

        unit = self._units.find_by_id(command.unit_id)
        # A autorização já conferiu o par; esta guarda não confia nela para escrever.
        if unit is None or unit.restaurant_id != command.restaurant_id:
            raise UnitNotFoundError(command.unit_id)

        changed = unit
        if command.name is not None:
            changed = changed.rename(command.name)
        if command.timezone is not None:
            changed = changed.change_timezone(command.timezone)
        with self._unit_of_work.transaction():
            if command.name is not None:
                self._units.update_name(changed)
            if command.timezone is not None:
                self._units.update_timezone(changed)
        return to_unit_result(changed)
