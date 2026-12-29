"""Fake de `PaymentProvider` em memória, sob as leis L-PP* (ADR 13.3.0001).

O que no provedor real acontece na mão do pagador ou sozinho (pagar, vencer, contestar) aqui são
métodos: `pay`, `expire` e `refund`. As falhas se armam antes: `unavailable`, `refuses` e
`loses_answers`, em que a cobrança nasce e a resposta não chega.
"""

import dataclasses
from datetime import date

from restaurant_hub.features.billing.application.errors import (
    ChargeRefusedError,
    PaymentProviderUnavailableError,
)
from restaurant_hub.features.billing.application.ports.out.payment_provider import (
    Charge,
    ChargeRequest,
    ChargeStatus,
    Payer,
    PaymentProvider,
)
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId


class InMemoryPaymentProvider:
    """Pagadores e cobranças em dicionários; `calls` registra cada operação."""

    def __init__(self) -> None:
        self.payers: dict[str, tuple[TenantId, Payer]] = {}
        self.charges: dict[str, Charge] = {}
        self.requests: dict[str, ChargeRequest] = {}
        self.calls: list[str] = []
        self.unavailable = False
        self.refuses = False
        self.loses_answers = False

    # ---- o port --------------------------------------------------------------

    def register_payer(self, tenant_id: TenantId, payer: Payer) -> str:
        self._enter("register_payer")
        for reference, (owner, known) in self.payers.items():
            if (owner, known.tax_id) == (tenant_id, payer.tax_id):
                self.payers[reference] = (owner, payer)
                return reference
        self._refuse()
        reference = f"payer-{len(self.payers) + 1}"
        self.payers[reference] = (tenant_id, payer)
        return reference

    def issue_charge(self, request: ChargeRequest) -> Charge:
        self._enter("issue_charge")
        for charge in self.charges.values():
            if charge.reference == request.reference and charge.status is not (
                ChargeStatus.CANCELLED
            ):
                return charge
        self._refuse()
        number = len(self.charges) + 1
        charge = Charge(
            reference=request.reference,
            provider_reference=f"charge-{number}",
            status=ChargeStatus.OPEN,
            amount=request.amount,
            due_on=request.due_on,
            payment_page_url=f"https://provider.invalid/pay/{number}",
        )
        self.charges[charge.provider_reference] = charge
        self.requests[charge.provider_reference] = request
        if self.loses_answers:
            raise PaymentProviderUnavailableError
        return charge

    def find_charge(self, provider_reference: str) -> Charge | None:
        self._enter("find_charge")
        return self.charges.get(provider_reference)

    def cancel_charge(self, provider_reference: str) -> None:
        self._enter("cancel_charge")
        if provider_reference in self.charges:
            self._change(provider_reference, status=ChargeStatus.CANCELLED)

    # ---- o que acontece fora daqui ---------------------------------------------

    def pay(self, provider_reference: str, paid_on: date | None = None) -> None:
        """O pagador paga na página, e o provedor confirma."""
        self._change(provider_reference, status=ChargeStatus.PAID, paid_on=paid_on)

    def expire(self, provider_reference: str) -> None:
        """O vencimento passou sem pagamento."""
        self._change(provider_reference, status=ChargeStatus.OVERDUE)

    def refund(self, provider_reference: str) -> None:
        """O dinheiro voltou ao pagador."""
        self._change(provider_reference, status=ChargeStatus.REFUNDED)

    # ---- núcleo ----------------------------------------------------------------

    def _enter(self, call: str) -> None:
        self.calls.append(call)
        if self.unavailable:
            raise PaymentProviderUnavailableError

    def _refuse(self) -> None:
        if self.refuses:
            raise ChargeRefusedError

    def _change(self, provider_reference: str, **changes: object) -> None:
        self.charges[provider_reference] = dataclasses.replace(
            self.charges[provider_reference],
            **changes,  # type: ignore[arg-type]
        )


_conforms: PaymentProvider = InMemoryPaymentProvider()
