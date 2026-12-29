"""Port de saída: persistência de `Delivery`.

**As leis** (pelo contrato, contra o fake e contra o Postgres):

- **L-DE1 — tudo é da unidade**, como L-CO1. A exceção é `erase_customer_data`, que não devolve dado
  nenhum.
- **L-DE2 — `update` é condicional à versão anterior**, como L-CO2: de duas mudanças simultâneas
  sobre a mesma versão, uma grava e a outra é recusada. O encerramento não passa por aqui: grava
  também a saída (`DeliveryRunRepository.close_delivery`).
- **L-DE3 — a lista é o intervalo `[start, end)` da criação**, por criação e, no empate, por id em
  ordem de codepoint.
- **L-DE4 — apagar o dado do cliente** atinge toda entrega criada **até** o instante, em qualquer
  estado e restaurante, que ainda o tenha: cliente e observação somem, a versão sobe e o resto
  fica. Repetir não muda nada.
- **L-DE5 — nenhuma falha mostra a linha.** A mensagem e a cadeia da exceção não levam dado do
  cliente (ADR 12.1.0002).
- **L-DE6 — o que ficou aberto** é o não encerrado criado **antes** do instante. Voltam as `limit`
  mais recentes, na ordem de L-DE3, e o total, que conta também as que não couberam.
- **L-DE7 — a chave do envio grava uma vez por unidade**, como L-CO4. A chave fica depois que o
  dado do cliente é apagado: não é dado dele.
"""

from collections.abc import Collection
from datetime import datetime
from typing import Protocol

from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    DeliveryId,
    TenantId,
    UnitId,
)


class DeliveryRepository(Protocol):
    """As entregas de cada unidade."""

    def add(self, delivery: Delivery, request_key: str | None = None) -> Delivery:
        """Insere a entrega, ou devolve a que a chave já gravou (L-DE7)."""
        ...

    def update(self, delivery: Delivery) -> None:
        """Grava sobre a versão imediatamente anterior (L-DE2).

        Raises:
            DeliveryNotFoundError: não existe na unidade.
            DeliveryVersionConflictError: a versão gravada não é a anterior.
        """
        ...

    def find_by_id(
        self, tenant_id: TenantId, unit_id: UnitId, delivery_id: DeliveryId
    ) -> Delivery | None:
        """A entrega da unidade, ou `None` (L-DE1)."""
        ...

    def list_by_ids(
        self, tenant_id: TenantId, unit_id: UnitId, delivery_ids: Collection[DeliveryId]
    ) -> tuple[Delivery, ...]:
        """As entregas pedidas que existem na unidade (L-DE1), sem ordem definida."""
        ...

    def list_created_between(
        self, tenant_id: TenantId, unit_id: UnitId, start: datetime, end: datetime
    ) -> tuple[Delivery, ...]:
        """As entregas da unidade criadas em `[start, end)` (L-DE3)."""
        ...

    def list_open_created_before(
        self, tenant_id: TenantId, unit_id: UnitId, before: datetime, limit: int
    ) -> tuple[tuple[Delivery, ...], int]:
        """As criadas antes do instante e ainda não encerradas, e quantas são ao todo (L-DE6)."""
        ...

    def erase_customer_data(self, created_until: datetime) -> int:
        """Apaga cliente e observação das entregas criadas até o instante (L-DE4).

        Returns:
            Quantas entregas perderam o dado.
        """
        ...
