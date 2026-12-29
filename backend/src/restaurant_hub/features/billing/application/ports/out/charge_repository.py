"""Port de saída: as cobranças que pedimos ao provedor e o que cada uma pagou.

**As leis** (provadas pelo contrato contra o fake e contra o Postgres):

- **L-CH1 — uma cobrança pendente por restaurante.** Pendente é a que não pagou período nenhum e
  não foi encerrada. `add` com outra pendente é defeito de quem chama, e o banco recusa.
- **L-CH2 — um pedido por vez.** Dentro de `issuing`, outro pedido do mesmo restaurante recebe
  `ChargeInProgressError` na hora; o de outro restaurante segue.
- **L-CH3 — uma cobrança paga um período, uma vez.** `settle` decide **sob o lock** da assinatura e
  grava assinatura, pagamento e cobrança juntos, ou nada. Repetir não chama `decide`.
- **L-CH4 — o restaurante é o da cobrança gravada.** Referência que não gravamos não paga nada.
- **L-CH5 — a encerrada ainda paga.** Encerrar só a tira do caminho; se o dinheiro dela chegar, é
  dinheiro do restaurante.
"""

from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from restaurant_hub.features.billing.domain.entities.charge import SubscriptionCharge
from restaurant_hub.features.billing.domain.entities.subscription import (
    Settlement,
    Subscription,
)
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId


class ChargeSettlement(StrEnum):
    """O que um pagamento confirmado mudou."""

    SETTLED = "settled"
    ALREADY_SETTLED = "already_settled"
    # A referência é nossa e já pagou um período, mas por **outra** cobrança do provedor: há
    # dinheiro sem período, e uma pessoa tem de olhar.
    PAID_TWICE = "paid_twice"
    UNKNOWN_CHARGE = "unknown_charge"


class ChargeRepository(Protocol):
    """As cobranças pedidas ao provedor."""

    def issuing(self, tenant_id: TenantId) -> AbstractContextManager[None]:
        """Reserva o pedido de cobrança do restaurante enquanto o bloco roda (L-CH2).

        Raises:
            ChargeInProgressError: outro pedido do mesmo restaurante está em curso.
        """
        ...

    def find_pending(self, tenant_id: TenantId) -> SubscriptionCharge | None:
        """A cobrança pendente do restaurante (L-CH1)."""
        ...

    def add(self, charge: SubscriptionCharge) -> None:
        """Grava a cobrança antes de pedi-la ao provedor."""
        ...

    def attach_provider_reference(self, reference: str, provider_reference: str) -> None:
        """Guarda a identidade que o provedor deu à cobrança."""
        ...

    def close(self, reference: str, closed_at: datetime) -> None:
        """Encerra a cobrança que não vai mais ser paga (L-CH5)."""
        ...

    def settle(
        self,
        reference: str,
        provider_reference: str,
        decide: Callable[[Subscription], Settlement],
    ) -> ChargeSettlement:
        """Registra que a cobrança foi paga (L-CH3, L-CH4). `decide` é pura."""
        ...
