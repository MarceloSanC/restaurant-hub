"""Fake de `PaymentProvider` em memória, sob as leis L-PP* (ADR 13.1.0003).

O que no provedor real acontece sozinho ou na mão do pagador (gerar a cobrança do mês, pagar,
vencer, contestar) aqui são métodos: `issue_next_charge`, `pay`, `expire` e `refund`. O fake
não sabe o que é um cartão: `pay` recebe só o meio usado.
"""

import dataclasses
from dataclasses import dataclass, field
from datetime import date, timedelta

from restaurant_hub.features.billing.application.errors import CollectionNotFoundError
from restaurant_hub.features.billing.application.ports.out.payment_provider import (
    Charge,
    ChargeStatus,
    CollectionRequest,
    PaymentMethod,
    PaymentProvider,
)
from restaurant_hub.features.billing.domain.value_objects.billing_calendar import BillingPeriod
from restaurant_hub.features.billing.domain.value_objects.money import Money

_UNPAID = frozenset({ChargeStatus.OPEN, ChargeStatus.OVERDUE})


@dataclass
class _Collection:
    request: CollectionRequest
    amount: Money
    next_due_on: date
    active: bool = True
    charges: dict[str, Charge] = field(default_factory=dict)


class InMemoryPaymentProvider:
    """As cobranças recorrentes num dicionário por referência."""

    def __init__(self) -> None:
        self._collections: dict[str, _Collection] = {}
        self._issued = 0

    # ---- o port --------------------------------------------------------------

    def start_collection(self, request: CollectionRequest) -> str:
        for reference, collection in self._collections.items():
            if collection.active and collection.request.tenant_id == request.tenant_id:
                return reference
        reference = f"collection-{len(self._collections) + 1}"
        self._collections[reference] = _Collection(request, request.amount, request.first_due_on)
        return reference

    def change_amount(self, reference: str, amount: Money) -> None:
        self._find(reference).amount = amount

    def stop_collection(self, reference: str) -> None:
        collection = self._find(reference)
        collection.active = False
        collection.charges = {
            key: charge
            for key, charge in collection.charges.items()
            if charge.status not in _UNPAID
        }

    def list_charges(self, reference: str) -> tuple[Charge, ...]:
        charges = self._find(reference).charges.values()
        return tuple(sorted(charges, key=lambda charge: (charge.due_on, charge.reference)))

    # ---- o que acontece fora daqui ---------------------------------------------

    def issue_next_charge(self, reference: str) -> Charge | None:
        """O provedor gera a cobrança do mês; `None` se a recorrência foi encerrada."""
        collection = self._find(reference)
        if not collection.active:
            return None
        self._issued += 1
        charge = Charge(
            reference=f"charge-{self._issued}",
            due_on=collection.next_due_on,
            amount=collection.amount,
            status=ChargeStatus.OPEN,
            payment_page_url=f"https://provider.invalid/pay/{self._issued}",
        )
        collection.charges[charge.reference] = charge
        month = BillingPeriod.month_from(
            collection.next_due_on, collection.request.first_due_on.day
        )
        collection.next_due_on = month.ends_on + timedelta(days=1)
        return charge

    def pay(self, charge: Charge, method: PaymentMethod, paid_on: date) -> None:
        """O pagador paga na página, por qualquer meio; o provedor confirma."""
        collection = self._holding(charge)
        chosen = collection.request.method
        assert chosen in (None, method), "a cobrança foi pedida com outro meio"
        self._replace(charge, status=ChargeStatus.PAID, paid_on=paid_on)

    def expire(self, charge: Charge) -> None:
        """O vencimento passou sem pagamento."""
        self._replace(charge, status=ChargeStatus.OVERDUE)

    def refund(self, charge: Charge) -> None:
        """O dinheiro voltou ao pagador."""
        self._replace(charge, status=ChargeStatus.REFUNDED)

    # ---- núcleo ----------------------------------------------------------------

    def _find(self, reference: str) -> _Collection:
        if reference not in self._collections:
            raise CollectionNotFoundError(reference)
        return self._collections[reference]

    def _holding(self, charge: Charge) -> _Collection:
        return next(c for c in self._collections.values() if charge.reference in c.charges)

    def _replace(self, charge: Charge, **changes: object) -> None:
        charges = self._holding(charge).charges
        charges[charge.reference] = dataclasses.replace(
            charges[charge.reference],
            **changes,  # type: ignore[arg-type]
        )


_conforms: PaymentProvider = InMemoryPaymentProvider()
