"""O pagamento de um período da assinatura, imutável.

**A identidade é o restaurante e o período**, não um número de recibo: um período se paga uma
vez, e é isso que torna repetir a marcação inofensivo (ADR 13.1.0002). Nenhum dado de cartão
existe aqui, nem o meio de pagamento: só quanto entrou e quando.
"""

from dataclasses import dataclass
from datetime import date, datetime

from restaurant_hub.features.billing.domain.exceptions.errors import (
    InvalidIdentifierError,
    InvalidReceiptError,
)
from restaurant_hub.features.billing.domain.value_objects.billing_calendar import BillingPeriod
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.money import Money


@dataclass(frozen=True)
class Receipt:
    """O que entrou e quem registrou.

    Attributes:
        amount: o valor recebido, que pode diferir do valor do plano (acordo comercial).
        received_on: o dia em que o dinheiro entrou.
        recorded_by: a conta que registrou — id de login, opaco aqui.
        recorded_at: o instante do registro, com fuso.
    """

    amount: Money
    received_on: date
    recorded_by: str
    recorded_at: datetime

    def __post_init__(self) -> None:
        if not self.recorded_by.strip():
            raise InvalidIdentifierError("autor do registro do pagamento")
        if self.recorded_at.tzinfo is None:
            raise InvalidReceiptError("o instante do registro precisa de fuso")

    def same_money_as(self, other: "Receipt") -> bool:
        """É o mesmo recebimento, mesmo registrado por outra pessoa ou em outra hora."""
        return (self.amount, self.received_on) == (other.amount, other.received_on)


@dataclass(frozen=True)
class Payment:
    """Um período pago de um restaurante."""

    tenant_id: TenantId
    period: BillingPeriod
    receipt: Receipt
