"""Fake de `OrderIntake`; obedece L-OI1 a L-OI3 (suíte de contrato)."""

from dataclasses import dataclass, field

from restaurant_hub.features.pos.application.ports.out.order_intake import (
    IntakeAnswer,
    IntakeOutcome,
    IntakeProblem,
    OrderIntake,
    PosOrder,
)
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials


@dataclass
class InMemoryOrderIntake:
    """O PDV em memória.

    Attributes:
        accepted: as chaves que a conta aceita.
        failure: a resposta de toda entrega, para o PDV com problema.
        received: o que chegou, por loja.
    """

    accepted: PosCredentials
    failure: IntakeAnswer | None = None
    received: list[tuple[str, PosOrder]] = field(default_factory=list)

    def send(self, credentials: PosCredentials, shop_id: str, order: PosOrder) -> IntakeAnswer:
        if self.failure is not None:
            return self.failure
        if credentials != self.accepted:
            return IntakeAnswer(IntakeOutcome.NOT_SENT, problem=IntakeProblem.KEYS_REFUSED)
        self.received.append((shop_id, order))
        return IntakeAnswer(IntakeOutcome.ACCEPTED, pos_order_id=f"pdv-{len(self.received)}")


_conforms: OrderIntake = InMemoryOrderIntake(PosCredentials("a", "s"))
