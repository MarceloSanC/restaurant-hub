"""Use case: o provedor avisou que uma cobrança mudou (ADR 13.3.0002).

**O aviso não é acreditado: ele só diz qual cobrança olhar.** O estado, o valor e a nossa
referência vêm do provedor, pela credencial da plataforma, e o restaurante vem da cobrança que
gravamos. Por isso o aviso repetido, atrasado, fora de ordem ou forjado por quem descobriu o token
não estende assinatura nenhuma: ou a cobrança está paga e ainda não contou, ou nada acontece.

Não recebe `AccessGuard`, porque não há ator: quem autentica o aviso é a borda, pelo token dele.
"""

import logging

from restaurant_hub.features.billing.application.dtos.commands import HandlePaymentNoticeCommand
from restaurant_hub.features.billing.application.ports.out.charge_repository import (
    ChargeRepository,
    ChargeSettlement,
)
from restaurant_hub.features.billing.application.ports.out.payment_provider import (
    ChargeStatus,
    PaymentProvider,
)
from restaurant_hub.features.billing.application.use_cases._charge_settlement import (
    settle_paid_charge,
)
from restaurant_hub.features.billing.domain.value_objects.plan import Plan
from restaurant_hub.shared.application.ports.out.clock import Clock

_log = logging.getLogger(__name__)


class HandlePaymentNoticeUseCase:
    """Confere a cobrança avisada e registra o pagamento, uma vez."""

    def __init__(
        self, charges: ChargeRepository, provider: PaymentProvider, plan: Plan, clock: Clock
    ) -> None:
        self._charges = charges
        self._provider = provider
        self._plan = plan
        self._clock = clock

    def execute(self, command: HandlePaymentNoticeCommand) -> None:
        """Não devolve o que aconteceu: para quem avisou, recebido é recebido.

        Raises:
            PaymentProviderUnavailableError: não deu para conferir; o provedor avisa de novo.
        """
        charge = self._provider.find_charge(command.provider_reference)
        if charge is None:
            return
        if charge.status is ChargeStatus.PAID:
            outcome = settle_paid_charge(self._charges, charge, self._plan, self._clock.now())
            _log.info("cobrança %s paga: %s", charge.provider_reference, outcome.value)
            if outcome is ChargeSettlement.UNKNOWN_CHARGE:
                _log.warning(
                    "a cobrança paga %s não foi pedida por esta plataforma",
                    charge.provider_reference,
                )
        elif charge.status is ChargeStatus.REFUNDED:
            # O período já pago fica: desfazer pagamento é decisão do dono da plataforma.
            _log.warning(
                "a cobrança %s foi devolvida ou contestada; a assinatura não muda sozinha",
                charge.provider_reference,
            )
