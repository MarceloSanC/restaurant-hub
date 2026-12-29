"""Use case: o nome das contas que lançaram o que uma página mostra (issue #437, ADR 0.0.0039).

Nasce para a fachada: inventory, ordering e pos guardam só o id de quem lançou. O endereço leva o
restaurante, então conta de outro restaurante é omitida como a inexistente, e o admin da
plataforma, que não é de restaurante nenhum, também.

Não autoriza e não recebe ator: só a fachada o chama, e é exclusão nomeada do inventário do ADR
0.0.0020. Quem chama pela fachada responde pela autorização do seu lado.
"""

from restaurant_hub.features.identity.application.dtos.commands import ReadAccountNamesCommand
from restaurant_hub.features.identity.application.dtos.results import AccountNamesResult
from restaurant_hub.features.identity.application.ports.out.user_repository import (
    UserRepository,
)


class ReadAccountNamesUseCase:
    """Devolve, numa leitura só, o nome de cada conta pedida que o tem."""

    def __init__(self, users: UserRepository) -> None:
        self._users = users

    def execute(self, command: ReadAccountNamesCommand) -> AccountNamesResult:
        """Sem conta pedida, não consulta; a falha do repositório sobe como é."""
        names = (
            self._users.list_names(command.tenant_id, command.user_ids) if command.user_ids else {}
        )
        return AccountNamesResult(names=names)
