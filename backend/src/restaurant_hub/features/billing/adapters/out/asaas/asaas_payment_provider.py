"""Adapter de `PaymentProvider` sobre a API do Asaas — L-PP1 a L-PP6 (ADR 13.3.0001).

Rotas usadas, todas da referência pública: clientes (listar, criar, atualizar) e cobranças (listar,
criar, recuperar, excluir). **Nenhum pedido leva cartão**: a cobrança nasce sem ele, e o pagador o
digita na `invoiceUrl`. Da resposta se leem só os campos abaixo; `creditCard`, que o Asaas devolve
depois do pagamento, é ignorado.
"""

import re
from collections.abc import Mapping
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Final

from restaurant_hub.features.billing.adapters.out.asaas import assumptions
from restaurant_hub.features.billing.adapters.out.asaas.asaas_client import AsaasClient
from restaurant_hub.features.billing.application.errors import PaymentProviderUnavailableError
from restaurant_hub.features.billing.application.ports.out.payment_provider import (
    Charge,
    ChargeRequest,
    ChargeStatus,
    Payer,
)
from restaurant_hub.features.billing.domain.exceptions.errors import InvalidMoneyError
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.money import Money
from restaurant_hub.features.billing.domain.value_objects.payment_method import PaymentMethod

_BILLING_TYPE: Final[Mapping[PaymentMethod, str]] = {
    PaymentMethod.CREDIT_CARD: "CREDIT_CARD",
    PaymentMethod.PIX: "PIX",
    PaymentMethod.BOLETO: "BOLETO",
}
_DESCRIPTION: Final = "Assinatura mensal do Restaurant Hub"
_PAGE_SIZE: Final = "100"  # o máximo da listagem
# O id vai no caminho da URL, e um deles chega num aviso: nada de `/`, `?`, `.` ou `%`.
_RESOURCE_ID: Final = re.compile(r"[A-Za-z0-9_\-]{1,64}")
_NOT_DIGIT_OR_LETTER: Final = re.compile(r"[^0-9A-Z]")


class AsaasPaymentProvider:
    """As cobranças do Asaas, no vocabulário do port."""

    def __init__(self, client: AsaasClient) -> None:
        self._client = client

    def register_payer(self, tenant_id: TenantId, payer: Payer) -> str:
        """L-PP2 — o Asaas aceita cliente duplicado, então se procura antes de criar.

        A busca é pela nossa referência, e o documento se compara aqui: assim ele não vai na URL.
        """
        contact = {"name": payer.name, "email": payer.email}
        for customer in self._list("/customers", tenant_id):
            if _tax_id(customer) == payer.tax_id:
                reference = _resource_id(customer)
                if {name: customer.get(name) for name in contact} != contact:
                    self._client.send("PUT", f"/customers/{reference}", contact)
                return reference
        created = self._client.send(
            "POST",
            "/customers",
            {**contact, "cpfCnpj": payer.tax_id, "externalReference": tenant_id},
        )
        return _resource_id(created)

    def issue_charge(self, request: ChargeRequest) -> Charge:
        """L-PP1 — a API não tem chave de idempotência; a nossa referência faz esse papel."""
        existing = [_to_charge(payment) for payment in self._list("/payments", request.reference)]
        for charge in sorted(existing, key=lambda charge: charge.status is not ChargeStatus.PAID):
            if charge.status is not ChargeStatus.CANCELLED:
                return charge
        created = self._client.send(
            "POST",
            "/payments",
            {
                "customer": request.payer_reference,
                "billingType": _BILLING_TYPE[request.method],
                # Duas casas (`Money`): o float mais próximo se escreve com as mesmas duas.
                "value": float(request.amount.amount),
                "dueDate": request.due_on.isoformat(),
                "description": _DESCRIPTION,
                "externalReference": request.reference,
            },
        )
        return _to_charge(created)

    def find_charge(self, provider_reference: str) -> Charge | None:
        """L-PP5 — sem `externalReference`, a cobrança é de outro uso da mesma conta."""
        if _RESOURCE_ID.fullmatch(provider_reference) is None:
            return None
        payment = self._client.get(f"/payments/{provider_reference}")
        if payment is None or not payment.get("externalReference"):
            return None
        return _to_charge(payment)

    def cancel_charge(self, provider_reference: str) -> None:
        """L-PP3."""
        self._client.delete(f"/payments/{provider_reference}")

    def _list(self, path: str, external_reference: str) -> list[dict[str, Any]]:
        """Os recursos com a nossa referência, conferida de novo aqui, sem os removidos."""
        query = {"externalReference": external_reference, "limit": _PAGE_SIZE}
        answer = self._client.get(path, query)
        items = None if answer is None else answer.get("data")
        if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
            raise PaymentProviderUnavailableError
        return [
            item
            for item in items
            if item.get("externalReference") == external_reference and not item.get("deleted")
        ]


def _tax_id(customer: Mapping[str, Any]) -> str:
    return _NOT_DIGIT_OR_LETTER.sub("", str(customer.get("cpfCnpj") or "").upper())


def _resource_id(resource: Mapping[str, Any]) -> str:
    raw = resource.get("id")
    if not isinstance(raw, str) or _RESOURCE_ID.fullmatch(raw) is None:
        raise PaymentProviderUnavailableError
    return raw


def _to_charge(payment: Mapping[str, Any]) -> Charge:
    """A cobrança da resposta. Campo que falta ou não se entende é falha, nunca um palpite."""
    value = payment.get("value")
    if isinstance(value, bool) or not isinstance(value, int | Decimal):
        raise PaymentProviderUnavailableError
    try:
        amount = Money(Decimal(value))
        due_on = date.fromisoformat(str(payment.get("dueDate")))
    except (InvalidMoneyError, InvalidOperation, ValueError):
        raise PaymentProviderUnavailableError from None
    return Charge(
        reference=str(payment.get("externalReference")),
        provider_reference=_resource_id(payment),
        status=assumptions.charge_status(payment),
        amount=amount,
        due_on=due_on,
        payment_page_url=assumptions.payment_page(payment),
        paid_on=assumptions.paid_on(payment),
    )
