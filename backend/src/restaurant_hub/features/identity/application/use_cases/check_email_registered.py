"""Use case: dizer se um e-mail já tem conta, em qualquer restaurante.

Nasce na Stage 13.5 para o cadastro público (ADR 13.5.0002 §1), que faz o mesmo trabalho com
e-mail livre e com e-mail usado. Por isso não reusa `FindAccountByEmailUseCase`: ele lê as
unidades só quando a conta existe, e a leitura a mais apareceria no tempo de resposta. Aqui é
uma consulta nos dois casos.

Conta pendente e conta desativada contam: o e-mail delas está tomado.

Não autoriza e não recebe ator: só a fachada o chama, e é exclusão nomeada do inventário do ADR
0.0.0020. **Quem chama não pode repetir a resposta a quem perguntou**: seria enumeração de contas.
"""

from restaurant_hub.features.identity.application.dtos.commands import (
    CheckEmailRegisteredCommand,
)
from restaurant_hub.features.identity.application.ports.out.user_repository import (
    UserRepository,
)


class CheckEmailRegisteredUseCase:
    """Uma consulta de existência, sem dado nenhum da conta."""

    def __init__(self, users: UserRepository) -> None:
        self._users = users

    def execute(self, command: CheckEmailRegisteredCommand) -> bool:
        """Se há conta com este e-mail. A falha do repositório sobe como é."""
        return self._users.exists_by_email(command.email)
