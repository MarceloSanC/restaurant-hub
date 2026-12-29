"""Schemas da cobrança pelo provedor (Stage 13.3).

O request recusa campo desconhecido: quem mandasse número de cartão receberia 422, não silêncio. A
resposta não traz os dados de quem paga de volta.
"""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict

from restaurant_hub.features.billing.application.dtos.results import ChargeResult
from restaurant_hub.features.billing.domain.value_objects.payment_method import PaymentMethod


class PayerRequest(BaseModel):
    """Quem paga. Vai para o provedor e não fica gravado aqui."""

    model_config = ConfigDict(extra="forbid")

    name: str
    tax_id: str
    email: str


class IssueChargeRequest(BaseModel):
    """O meio escolhido e quem paga; o valor é o da assinatura."""

    model_config = ConfigDict(extra="forbid")

    method: PaymentMethod
    payer: PayerRequest


class ChargeResponse(BaseModel):
    """A cobrança do próximo período.

    `status` é `open`, com a página em que se paga, ou `paid`: a cobrança já estava paga e a
    assinatura foi estendida, então `payment_page_url` é `null` e não há o que pagar.
    """

    status: Literal["open", "paid"]
    method: PaymentMethod
    amount: str
    due_on: date
    payment_page_url: str | None

    @classmethod
    def from_result(cls, result: ChargeResult) -> "ChargeResponse":
        """Do result da application."""
        return cls(
            status="paid" if result.paid else "open",
            method=result.method,
            amount=str(result.amount),
            due_on=result.due_on,
            payment_page_url=result.payment_page_url,
        )


class PaymentNoticeResponse(BaseModel):
    """O recibo do aviso, igual para todos."""

    received: bool
