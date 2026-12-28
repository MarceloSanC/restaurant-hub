"""Use case: consultar o e-mail de login de um lote de contas.

Nasce na issue #322 para a fachada (ADR 4.6.0001 §4): o aviso de publicação da
escala (Stage 4.6) vai ao **e-mail de login** de cada funcionário afetado (ADR
3.1.0002), e scheduling conhece o login pelo vínculo do registro de staff. Até
aqui scheduling lia a conta por um chamável montado no `composition_root` sobre
`UserRepository.find_by_id`, contornando a fachada; este use case é a leitura
pelo dono da conta.

**Só leitura.** Um `UserRepository.find_by_id` por id pedido, em ordem estável.

**O endereço é (tenant, ids), não só os ids.** Conta de outro tenant, ou sem
tenant (`platform_admin`), é omitida como a desconhecida: quem pergunta pelo
e-mail de uma conta alheia não aprende nem que ela existe — o mesmo endereço de
`GetUnitTimezoneUseCase`.

**Conta desconhecida é omitida, não erro**, como o `None` de `GetAccountRoleUseCase`:
o vínculo de staff pode apontar para uma conta que o consumidor não precisa
distinguir da ausente.

**Conta desativada é omitida** (issue #259, ADR 0.0.0036): o aviso de escala não vai para
quem não entra mais. O vínculo dela com o registro de funcionário continua em staff, e a
reativação devolve o aviso.

Não autoriza e não recebe ator: só a fachada o chama, e é exclusão nomeada do
inventário do ADR 0.0.0020. Quem chama pela fachada responde pela autorização do
seu lado, antes de perguntar — em scheduling, `PublishScheduleUseCase` autoriza a
publicação antes de avisar.
"""

from restaurant_hub.features.identity.application.dtos.commands import GetLoginEmailsCommand
from restaurant_hub.features.identity.application.dtos.results import LoginEmailResult
from restaurant_hub.features.identity.application.ports.out.user_repository import (
    UserRepository,
)


class GetLoginEmailsUseCase:
    """Devolve o e-mail de login das contas pedidas que são do tenant e estão ativas."""

    def __init__(self, users: UserRepository) -> None:
        self._users = users

    def execute(self, command: GetLoginEmailsCommand) -> tuple[LoginEmailResult, ...]:
        """Uma entrada por conta ativa pedida do tenant, na ordem dos ids.

        Raises:
            Exception: a falha do repositório sobe como é — omiti-la faria o
                consumidor tratar "o banco caiu" como "ninguém tem login".
        """
        emails: list[LoginEmailResult] = []
        for user_id in sorted(command.user_ids):
            user = self._users.find_by_id(user_id)
            if user is not None and user.is_active and user.tenant_id == command.tenant_id:
                emails.append(LoginEmailResult(user_id=user.id, email=user.email))
        return tuple(emails)
