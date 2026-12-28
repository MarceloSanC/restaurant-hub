"""Commands do BC billing. Levam o ator, fora do `repr`: o use case autoriza de novo."""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from restaurant_hub.features.billing.application.ports.out.access_guard import Actor
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId


@dataclass(frozen=True)
class RecordPaymentCommand:
    """O admin da plataforma marca um pagamento recebido por fora.

    Attributes:
        tenant_id: o restaurante que pagou.
        period_starts_on: o início do período pago; com o restaurante, é a identidade do
            pagamento, e repetir o command não o registra duas vezes.
        amount: o valor recebido, em reais.
        received_on: o dia em que o dinheiro entrou.
    """

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    period_starts_on: date
    amount: Decimal
    received_on: date
