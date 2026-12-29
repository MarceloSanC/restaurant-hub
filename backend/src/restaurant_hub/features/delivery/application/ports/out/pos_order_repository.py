"""Port de saída: que pedido do PDV virou que entrega (Stage 12.5, ADR 12.5.0001).

**As leis** (pelo contrato, contra o fake e contra o Postgres):

- **L-PO1 — um pedido vira no máximo uma entrega** na unidade, também entre importações
  simultâneas e depois que o dado do cliente foi apagado: o que já veio não volta nem muda.
- **L-PO2 — a importação é uma gravação só**: as entregas novas, os cancelamentos e as saídas que
  eles acertam entram juntos ou não entram.
- **L-PO3 — o cancelamento do PDV só age na primeira vez que é visto.** `cancel` recebe a entrega já
  travada e devolve a encerrada, ou `None` para não mexer; a saída aberta que a leva é acertada como
  em L-RU4. Se alguém a puser depois para sair de novo, a importação seguinte não a encerra, tenha a
  primeira a encerrado ou só avisado que ela já tinha saído.
- **L-PO4 — tudo é da unidade**, como L-DE1: o pedido cancelado que não veio para ela é ignorado.
- **L-PO5 — nenhuma falha mostra a linha**, como L-DE5.
"""

from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from typing import Protocol

from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.value_objects.identifiers import TenantId, UnitId


@dataclass(frozen=True)
class ArrivedOrder:
    """Um pedido do PDV e a entrega pendente que ele vira."""

    order_id: str
    delivery: Delivery


@dataclass(frozen=True)
class ImportOutcome:
    """O que a gravação fez.

    Attributes:
        imported: as entregas novas, na ordem recebida.
        cancelled: as que o cancelamento encerrou agora.
        untouched: as de pedido cancelado em que não se mexeu, como estavam sob a trava.
    """

    imported: tuple[Delivery, ...]
    cancelled: tuple[Delivery, ...]
    untouched: tuple[Delivery, ...]


class PosOrderRepository(Protocol):
    """Os pedidos do PDV já trazidos, por unidade."""

    def list_known(
        self, tenant_id: TenantId, unit_id: UnitId, order_ids: Collection[str]
    ) -> frozenset[str]:
        """Quais destes pedidos já viraram entrega na unidade."""
        ...

    def apply_import(
        self,
        tenant_id: TenantId,
        unit_id: UnitId,
        arrived: Sequence[ArrivedOrder],
        cancelled_order_ids: Collection[str],
        cancel: Callable[[Delivery], Delivery | None],
    ) -> ImportOutcome:
        """Grava as entregas novas e aplica os cancelamentos (L-PO1 a L-PO3)."""
        ...
