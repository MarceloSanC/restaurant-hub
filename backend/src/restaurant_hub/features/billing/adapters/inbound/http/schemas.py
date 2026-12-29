"""Schemas Pydantic do BC billing. Pydantic vive só aqui (LAYOUT §7).

**Dinheiro viaja como texto**, nos dois sentidos (`"150.00"`), como a quantidade de estoque: um
número JSON passa por ponto flutuante em quase todo cliente. Número no lugar do texto é 422.

O request recusa campo desconhecido: quem mandasse número de cartão receberia 422, não silêncio.
"""

import re
from datetime import date
from decimal import Decimal
from typing import Final

from pydantic import BaseModel, ConfigDict

from restaurant_hub.features.billing.application.dtos.results import SubscriptionResult
from restaurant_hub.features.billing.domain.entities.subscription import SubscriptionStatus
from restaurant_hub.features.billing.domain.exceptions.errors import InvalidMoneyError

# Só dígitos ASCII e ponto decimal. `Decimal()` aceitaria também `1_000`, `1e3`, `NaN`, espaço
# em volta e dígitos de outros alfabetos.
_DECIMAL_TEXT: Final = re.compile(r"[0-9]{1,20}(\.[0-9]{1,20})?")


def to_amount(raw: str) -> Decimal:
    """Texto → `Decimal`; teto, zero e casas decimais são do domínio.

    Raises:
        InvalidMoneyError: não é um número decimal com ponto (422).
    """
    if _DECIMAL_TEXT.fullmatch(raw) is None:
        raise InvalidMoneyError("use só dígitos e ponto decimal, como 150.00")
    return Decimal(raw)


class RecordPaymentRequest(BaseModel):
    """O pagamento recebido por fora; o período pago está no endereço."""

    model_config = ConfigDict(extra="forbid")

    amount: str
    received_on: date


class BillingPeriodResponse(BaseModel):
    """Um período, com os dois dias incluídos."""

    starts_on: date
    ends_on: date


class SubscriptionResponse(BaseModel):
    """A assinatura hoje.

    `next_period.starts_on` é o que vai no endereço para marcar o próximo pagamento.
    `unit_price` e `monthly_amount` são `null` enquanto o preço não foi configurado.
    `read_only_from` é a data do aviso ao dono; `read_only` diz que ela já passou. Com o bloqueio
    desligado no servidor são sempre `null` e `false`, seja qual for o `status`.
    """

    tenant_id: str
    restaurant_name: str
    status: SubscriptionStatus
    trial_ends_on: date | None
    paid_through: date | None
    suspends_on: date | None
    cancelled_on: date | None
    next_period: BillingPeriodResponse
    unit_count: int
    unit_price: str | None
    monthly_amount: str | None
    read_only: bool
    read_only_from: date | None

    @classmethod
    def from_result(cls, result: SubscriptionResult) -> "SubscriptionResponse":
        """Do result da application."""
        return cls(
            tenant_id=result.tenant_id,
            restaurant_name=result.restaurant_name,
            status=result.status,
            trial_ends_on=result.trial_ends_on,
            paid_through=result.paid_through,
            suspends_on=result.suspends_on,
            cancelled_on=result.cancelled_on,
            next_period=BillingPeriodResponse(
                starts_on=result.next_period.starts_on, ends_on=result.next_period.ends_on
            ),
            unit_count=result.unit_count,
            unit_price=_amount_text(result.unit_price),
            monthly_amount=_amount_text(result.monthly_amount),
            read_only=result.read_only,
            read_only_from=result.read_only_from,
        )


def _amount_text(amount: Decimal | None) -> str | None:
    return None if amount is None else str(amount)
