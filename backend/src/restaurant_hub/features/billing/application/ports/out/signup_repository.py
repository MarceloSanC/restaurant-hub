"""Port de saída: os cadastros públicos e a contagem de tentativas (ADRs 13.5.0001 e 13.5.0002).

**As leis** (provadas pelo contrato contra o fake e contra o Postgres):

- **L-SG1 — contar e gravar são um ato só.** Pedidos simultâneos não passam do limite. O pedido
  recusado não grava nada e não conta.
- **L-SG2 — a origem e o e-mail contam separados**, e basta um dos dois no teto para recusar.
- **L-SG3 — o que venceu some.** Cada `register`, aceito ou recusado, apaga as tentativas fora
  da janela e os cadastros não confirmados cujo link venceu. O confirmado fica: é o registro do
  aceite dos termos.
- **L-SG4 — a confirmação grava o instante e o teste juntos**, ou nenhum dos dois. Repetida, o
  teste passa a ser o da última vez, e o que já foi pago não muda.
"""

from datetime import datetime
from typing import Protocol

from restaurant_hub.features.billing.domain.entities.signup import Signup
from restaurant_hub.features.billing.domain.entities.subscription import Subscription
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.signup_limits import SignupLimits


class SignupRepository(Protocol):
    """Os cadastros pendentes e confirmados."""

    def register(self, signup: Signup, *, origin: str, limits: SignupLimits) -> bool:
        """Grava o cadastro e conta a tentativa, em `accepted_at`.

        `False` se a origem ou o e-mail já está no limite (L-SG1, L-SG2).
        """
        ...

    def find_by_fingerprint(self, fingerprint: str) -> Signup | None:
        """O cadastro do link, **sem filtro** de prazo: quem decide é `Signup.is_open`."""
        ...

    def confirm(self, tenant_id: TenantId, confirmed_at: datetime, trial: Subscription) -> bool:
        """Grava a confirmação e o teste (L-SG4). `False` se o cadastro já não existe."""
        ...
