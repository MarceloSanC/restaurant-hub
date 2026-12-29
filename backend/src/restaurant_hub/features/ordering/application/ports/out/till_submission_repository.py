"""Port de saída: os envios de pedido ao caixa (Stage 11.5, ADR 11.5.0001).

Quem **cria** o envio é `OrderRepository.place` (L-OR7), na gravação do pedido.

**As leis** (suíte de contrato, contra o fake e o Postgres):

- **L-TS1** — o envio volta como foi gravado.
- **L-TS2** — `save` grava só se a versão gravada é a anterior à recebida, e diz se gravou: de duas
  execuções do comando que começam o mesmo envio, uma o leva.
- **L-TS3** — `list_due` traz os que `due_at` já alcançou, do mais antigo para o mais novo; no
  empate, pelo id do pedido.
- **L-TS4** — `list_open` traz os que precisam de atenção em `now` (`needs_attention`, com o
  cancelamento do pedido de agora), na ordem em que os pedidos foram feitos.
- **L-TS5** — tudo é da unidade e do restaurante pedidos, menos `list_due_units`, que atravessa os
  restaurantes, devolve só endereços e serve só ao comando.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from restaurant_hub.features.ordering.domain.entities.till_submission import TillSubmission
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    OrderId,
    TenantId,
    UnitId,
)


@dataclass(frozen=True)
class DueUnit:
    """O endereço de uma unidade com envio na hora."""

    tenant_id: TenantId
    unit_id: UnitId


class TillSubmissionRepository(Protocol):
    """Persistência de `TillSubmission`."""

    def find_by_order(
        self, tenant_id: TenantId, unit_id: UnitId, order_id: OrderId
    ) -> TillSubmission | None:
        """O envio do pedido, ou `None` (L-TS1, L-TS5)."""
        ...

    def save(self, submission: TillSubmission) -> bool:
        """Grava por cima da versão anterior; `False` se ela já não era a gravada (L-TS2)."""
        ...

    def list_due(
        self, tenant_id: TenantId, unit_id: UnitId, now: datetime
    ) -> tuple[TillSubmission, ...]:
        """Os envios na hora (L-TS3)."""
        ...

    def list_open(
        self, tenant_id: TenantId, unit_id: UnitId, now: datetime
    ) -> tuple[TillSubmission, ...]:
        """Os que a equipe precisa ver (L-TS4)."""
        ...

    def list_due_units(self, now: datetime) -> tuple[DueUnit, ...]:
        """As unidades com envio na hora, em ordem de restaurante e unidade (L-TS5)."""
        ...
