"""Port de saída: persistência de `DeliveryRun` e das entregas que ela muda (ADR 12.3.0001).

**As leis** (pelo contrato, contra o fake e contra o Postgres):

- **L-RU1 — tudo é da unidade**, como L-CO1.
- **L-RU2 — a saída e as entregas são uma gravação só.** Cada entrega é condicional à versão
  anterior dela (L-DE2), e a saída, à dela; se uma é recusada, nada muda.
- **L-RU3 — uma entrega está em no máximo uma saída aberta**, também entre gravações simultâneas. A
  segunda é recusada inteira.
- **L-RU4 — encerrar a entrega acerta a saída.** `close_delivery` relê a saída aberta que leva a
  entrega **depois** de travá-la, e grava as duas. De dois desfechos simultâneos na mesma saída,
  valem os dois.
- **L-RU5 — a lista é o intervalo `[start, end)` da criação**, como L-DE3.
- **L-RU6 — o que ficou aberto**, como L-DE6: em montagem ou em rota.
"""

from collections.abc import Callable, Sequence
from datetime import datetime
from typing import Protocol

from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.entities.delivery_run import DeliveryRun
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    RunId,
    TenantId,
    UnitId,
)


class DeliveryRunRepository(Protocol):
    """As saídas de cada unidade."""

    def add(self, run: DeliveryRun, deliveries: Sequence[Delivery]) -> None:
        """Insere a saída e grava as entregas que ela mudou (L-RU2).

        Raises:
            DeliveryInOpenRunError: L-RU3.
            DeliveryNotFoundError, DeliveryVersionConflictError: L-DE2.
        """
        ...

    def update(self, run: DeliveryRun, deliveries: Sequence[Delivery]) -> None:
        """Grava a saída sobre a versão anterior, e as entregas que ela mudou (L-RU2).

        Raises:
            RunNotFoundError: não existe na unidade.
            RunVersionConflictError: a versão gravada não é a anterior.
            DeliveryInOpenRunError: L-RU3.
            DeliveryNotFoundError, DeliveryVersionConflictError: L-DE2.
        """
        ...

    def close_delivery(
        self, delivery: Delivery, settle: Callable[[DeliveryRun], DeliveryRun]
    ) -> None:
        """Grava a entrega encerrada e, na saída aberta que a leva, o que `settle` devolver (L-RU4).

        Sem saída aberta com ela, grava só a entrega.

        Raises:
            DeliveryNotFoundError, DeliveryVersionConflictError: L-DE2.
        """
        ...

    def find_by_id(self, tenant_id: TenantId, unit_id: UnitId, run_id: RunId) -> DeliveryRun | None:
        """A saída da unidade, ou `None` (L-RU1)."""
        ...

    def list_created_between(
        self, tenant_id: TenantId, unit_id: UnitId, start: datetime, end: datetime
    ) -> tuple[DeliveryRun, ...]:
        """As saídas da unidade abertas em `[start, end)` (L-RU5)."""
        ...

    def list_open_created_before(
        self, tenant_id: TenantId, unit_id: UnitId, before: datetime, limit: int
    ) -> tuple[tuple[DeliveryRun, ...], int]:
        """As criadas antes do instante e ainda abertas, e quantas são ao todo (L-RU6)."""
        ...
