"""Fake de `Till`: o caixa que responde o que o teste mandar (L-TL1 a L-TL3)."""

from collections.abc import Callable
from dataclasses import dataclass, field

from restaurant_hub.features.ordering.application.ports.out.till import (
    Till,
    TillAnswer,
    TillOrder,
    TillOutcome,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import TenantId, UnitId


@dataclass
class InMemoryTill:
    """O PDV de mentira.

    Attributes:
        connected: as unidades ligadas; nasce sem nenhuma.
        answers: as próximas respostas, em ordem; acabando, tudo é aceito.
        received: os pedidos que chegaram a `send`, na ordem.
        on_send: chamado no meio do envio, para o que acontece enquanto a rede anda.
    """

    connected: set[tuple[str, str]] = field(default_factory=set)
    answers: list[TillAnswer] = field(default_factory=list)
    received: list[TillOrder] = field(default_factory=list)
    on_send: Callable[[], None] = lambda: None

    def is_connected(self, tenant_id: TenantId, unit_id: UnitId) -> bool:
        return (tenant_id, unit_id) in self.connected

    def send(self, tenant_id: TenantId, unit_id: UnitId, order: TillOrder) -> TillAnswer:
        self.received.append(order)
        self.on_send()
        if self.answers:
            return self.answers.pop(0)
        return TillAnswer(TillOutcome.ACCEPTED, till_order_id=f"pdv-{len(self.received)}")


_conforms: Till = InMemoryTill()
