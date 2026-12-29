"""O limite de tentativas das rotas sem login que recebem um e-mail (ADR 0.0.0038).

**Conta antes de procurar a conta**, com o que veio no pedido: e-mail com conta e sem conta gastam
o mesmo limite e recebem a mesma recusa.

**O e-mail só conta junto com a origem.** Contado sozinho, quem soubesse o e-mail de alguém
trancaria a conta dele de qualquer lugar.
"""

from dataclasses import dataclass

from restaurant_hub.features.identity.application.errors import TooManyAttemptsError
from restaurant_hub.features.identity.domain.value_objects.email import Email
from restaurant_hub.shared.application.ports.out.request_limiter import RequestLimiter


@dataclass(frozen=True)
class AttemptLimits:
    """Quantas tentativas cabem num minuto; os números vêm da configuração.

    Attributes:
        per_origin: de um mesmo endereço de rede, para qualquer e-mail.
        per_account: de um mesmo endereço de rede para um mesmo e-mail, tenha ele conta ou não.
    """

    per_origin: int
    per_account: int


class AttemptGate:
    """A primeira instrução de quem recebe um e-mail sem login."""

    def __init__(self, limiter: RequestLimiter, limits: AttemptLimits) -> None:
        self._limiter = limiter
        self._limits = limits

    def admit(self, origin: str, email: Email) -> None:
        """Conta a tentativa.

        A origem vem antes: a recusada não cria contagem para o e-mail que inventou.

        Raises:
            TooManyAttemptsError: a origem, ou ela com este e-mail, passou do limite do minuto.
        """
        self._count(f"origin:{origin}", self._limits.per_origin)
        self._count(f"account:{origin} {email.value}", self._limits.per_account)

    def _count(self, key: str, limit: int) -> None:
        retry_after = self._limiter.hit(key, limit=limit)
        if retry_after is not None:
            raise TooManyAttemptsError(retry_after)
