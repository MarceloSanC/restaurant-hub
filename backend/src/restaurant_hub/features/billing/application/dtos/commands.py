"""Commands do BC billing. Levam o ator, fora do `repr`: o use case autoriza de novo."""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from restaurant_hub.features.billing.application.ports.out.access_guard import Actor
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.payment_method import PaymentMethod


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


# --- cobrança pelo provedor (Stage 13.3) -------------------------------------------------


@dataclass(frozen=True)
class IssueChargeCommand:
    """O dono pede a cobrança do próximo período, para pagar na página do provedor.

    Attributes:
        tenant_id: o restaurante dele.
        method: o meio escolhido.
        payer_name: nome ou razão social de quem paga.
        payer_tax_id: CPF ou CNPJ, com ou sem pontuação.
        payer_email: para onde o provedor manda a cobrança.
    """

    actor: Actor = field(repr=False)
    tenant_id: TenantId
    method: PaymentMethod
    payer_name: str = field(repr=False)
    payer_tax_id: str = field(repr=False)
    payer_email: str = field(repr=False)


@dataclass(frozen=True)
class HandlePaymentNoticeCommand:
    """O provedor avisou que algo mudou numa cobrança.

    Só leva **qual** cobrança. O que o aviso diz que aconteceu não entra: o use case pergunta ao
    provedor (ADR 13.3.0002). Não tem ator: quem autentica o aviso é a borda, pelo token dele.
    """

    provider_reference: str
