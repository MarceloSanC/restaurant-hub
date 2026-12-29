"""Use case: emitir o ator de sistema de um comando sem usuário (issue #75, ADR 0.0.0037).

É como um driver fora do HTTP (o comando agendado do ponto, o das vendas) obtém o ator que os use
cases exigem. O ator nasce preso a **um** restaurante e a **uma** finalidade; o que ele pode está
em `SystemPurpose.permissions`, e quem decide continua sendo `AuthorizeActionUseCase`.

**Não autoriza, e é exclusão nomeada do inventário do ADR 0.0.0020**: não há ator antes dele. A
autoridade é a de quem opera o processo. Por isso só a fachada e a montagem de identity o importam,
e nenhuma borda HTTP o alcança.
"""

from restaurant_hub.features.identity.application.dtos.access_principal import (
    AccessPrincipal,
    issue_system_principal,
)
from restaurant_hub.features.identity.application.dtos.commands import IssueSystemActorCommand
from restaurant_hub.features.identity.application.errors import RestaurantNotFoundError
from restaurant_hub.features.identity.application.ports.out.restaurant_repository import (
    RestaurantRepository,
)


class IssueSystemActorUseCase:
    """Emite o ator de sistema de uma finalidade para um restaurante que existe."""

    def __init__(self, restaurants: RestaurantRepository) -> None:
        self._restaurants = restaurants

    def execute(self, command: IssueSystemActorCommand) -> AccessPrincipal:
        """Devolve o ator, opaco para quem o usa.

        Raises:
            RestaurantNotFoundError: o restaurante não existe; sem esta checagem, uma permissão
                do restaurante inteiro passaria sobre um tenant inventado.
        """
        if self._restaurants.find_by_id(command.tenant_id) is None:
            raise RestaurantNotFoundError(command.tenant_id)
        return issue_system_principal(purpose=command.purpose, tenant_id=command.tenant_id)
