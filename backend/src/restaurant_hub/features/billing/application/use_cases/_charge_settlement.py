"""O pagamento confirmado pelo provedor vira um período pago — um caminho só para ele.

Chega-se aqui pelo aviso do provedor e pelo dono que volta à cobrança antes de o aviso chegar.
"""

import logging
from datetime import datetime
from typing import Final

from restaurant_hub.features.billing.application.ports.out.charge_repository import (
    ChargeRepository,
    ChargeSettlement,
)
from restaurant_hub.features.billing.application.ports.out.payment_provider import Charge
from restaurant_hub.features.billing.domain.entities.payment import Receipt
from restaurant_hub.features.billing.domain.entities.subscription import (
    Settlement,
    Subscription,
)
from restaurant_hub.features.billing.domain.value_objects.billing_calendar import billing_date
from restaurant_hub.features.billing.domain.value_objects.plan import Plan

# Quem registrou, no lugar da conta do admin. Não colide: id de conta é UUID.
PROVIDER_RECORDER: Final = "payment_provider"

_log = logging.getLogger(__name__)


def settle_paid_charge(
    charges: ChargeRepository, charge: Charge, plan: Plan, now: datetime
) -> ChargeSettlement:
    """Paga, com a cobrança, o próximo período **de agora** (ADR 13.3.0001 §3).

    `charge` tem de estar paga no provedor; quem chama confere. O restaurante sai da cobrança que
    gravamos (L-CH4).
    """
    today = billing_date(now)
    grace_days = plan.overdue_grace_days
    receipt = Receipt(
        amount=charge.amount,
        # O relógio do provedor pode virar o dia antes do nosso.
        received_on=min(charge.paid_on or today, today),
        recorded_by=PROVIDER_RECORDER,
        recorded_at=now,
    )

    def decide(subscription: Subscription) -> Settlement:
        starts_on = subscription.next_period(today, grace_days=grace_days).starts_on
        return subscription.settle(
            starts_on, receipt, recorded=None, today=today, grace_days=grace_days
        )

    outcome = charges.settle(charge.reference, charge.provider_reference, decide)
    if outcome is ChargeSettlement.PAID_TWICE:
        _log.error(
            "a cobrança %s do provedor foi paga, mas a referência dela já pagou um período por "
            "outra cobrança: há dinheiro sem período",
            charge.provider_reference,
        )
    return outcome
