"""A cobrança que pedimos ao provedor para o dono pagar um período (ADR 13.3.0001).

**Ela não nomeia o período.** O que o dinheiro paga se decide quando ele é confirmado: é o
próximo período de então. Entre pedir e pagar, o admin pode ter marcado o mesmo mês por fora, ou a
assinatura pode ter sido suspensa e recomeçado.
"""

from dataclasses import dataclass
from datetime import date, datetime

from restaurant_hub.features.billing.domain.exceptions.errors import (
    InvalidIdentifierError,
    InvalidReceiptError,
)
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.money import Money
from restaurant_hub.features.billing.domain.value_objects.payment_method import PaymentMethod


@dataclass(frozen=True)
class SubscriptionCharge:
    """Uma cobrança nossa, gravada **antes** de existir no provedor.

    Attributes:
        reference: a nossa identidade dela, sorteada; é por ela que o provedor nos devolve o
            pagamento, e é daqui, nunca do aviso, que sai o restaurante.
        tenant_id: o restaurante que paga.
        requested_by: a conta que pediu — id de login, opaco aqui; o admin que entrou como dono
            aparece como ele mesmo (ADR 0.0.0029).
        payer_reference: quem paga, no cadastro do provedor. Nome, documento e e-mail não ficam.
        method: o meio escolhido.
        amount: o valor pedido.
        due_on: o vencimento.
        created_at: o instante do pedido, com fuso.
        provider_reference: a identidade no provedor; `None` até ele responder.
    """

    reference: str
    tenant_id: TenantId
    requested_by: str
    payer_reference: str
    method: PaymentMethod
    amount: Money
    due_on: date
    created_at: datetime
    provider_reference: str | None = None

    def __post_init__(self) -> None:
        if not self.reference.strip():
            raise InvalidIdentifierError("cobrança")
        if not self.requested_by.strip():
            raise InvalidIdentifierError("autor do pedido de cobrança")
        if self.created_at.tzinfo is None:
            raise InvalidReceiptError("o instante da cobrança precisa de fuso")

    def asks_the_same(self, payer_reference: str, method: PaymentMethod, amount: Money) -> bool:
        """O pedido novo é o que esta cobrança já faz; o vencimento não conta."""
        return (self.payer_reference, self.method, self.amount) == (
            payer_reference,
            method,
            amount,
        )
