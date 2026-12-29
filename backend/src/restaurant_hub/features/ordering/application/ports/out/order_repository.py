"""Port de saída: os pedidos e a fila da cozinha.

**As leis** (suíte de contrato, contra o fake e o Postgres):

- **L-OR1** — `place` lê o atendimento, decide e grava como uma operação: nenhum pedido entra num
  atendimento que está sendo encerrado. Se `decide` levanta, nada é gravado e a exceção sai crua.
- **L-OR2** — o pedido volta como foi gravado, com os itens na ordem em que entraram.
- **L-OR3** — `update_status` grava só o estado, quem o mudou e a versão, e só se a versão gravada
  é a anterior à do pedido recebido: de duas mudanças simultâneas, uma grava e a outra é recusada.
- **L-OR4** — toda leitura e escrita é da unidade e do restaurante pedidos.
- **L-OR5** — `list_pending` traz os pedidos por entregar da unidade, e `list_by_service` todos os
  do atendimento, do mais antigo para o mais novo; no empate, pelo id.
- **L-OR6** — um atendimento tem no máximo um pedido por `request_key`, também sob concorrência:
  `place` com chave já gravada nele não grava, e devolve o pedido que a tem.
- **L-OR7** — `place` com `to_till` grava o envio ao caixa (`TillSubmission.of`) junto com o pedido:
  os dois, ou nenhum. O pedido repetido não ganha outro.
- **L-OR8** — `list_by_ids` traz os pedidos pedidos que são da unidade, na ordem de L-OR5.
"""

from collections.abc import Callable
from typing import Protocol

from restaurant_hub.features.ordering.domain.entities.order import Order
from restaurant_hub.features.ordering.domain.entities.table_service import TableService
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    OrderId,
    TableServiceId,
    TenantId,
    UnitId,
)


class OrderRepository(Protocol):
    """Persistência de `Order`."""

    def place(
        self,
        tenant_id: TenantId,
        unit_id: UnitId,
        service_id: TableServiceId,
        decide: Callable[[TableService], Order],
        *,
        to_till: bool = False,
    ) -> Order:
        """Grava o pedido que `decide(atendimento)` devolver (L-OR1), ou devolve o repetido (L-OR6).

        `to_till` registra também o envio ao caixa (L-OR7).

        Raises:
            TableServiceNotFoundError: a unidade não tem este atendimento.
        """
        ...

    def find_by_id(self, tenant_id: TenantId, unit_id: UnitId, order_id: OrderId) -> Order | None:
        """O pedido da unidade, ou `None` (L-OR2, L-OR4)."""
        ...

    def find_by_request_key(
        self, tenant_id: TenantId, unit_id: UnitId, service_id: TableServiceId, request_key: str
    ) -> Order | None:
        """O pedido do atendimento com esta chave de envio, ou `None` (L-OR4, L-OR6)."""
        ...

    def update_status(self, order: Order) -> None:
        """Grava o estado de um pedido existente (L-OR3).

        Raises:
            OrderNotFoundError: a unidade não tem este pedido.
            OrderVersionConflictError: a versão gravada não é a anterior à de `order`.
        """
        ...

    def list_by_service(
        self, tenant_id: TenantId, unit_id: UnitId, service_id: TableServiceId
    ) -> tuple[Order, ...]:
        """Os pedidos do atendimento, inclusive entregues e cancelados (L-OR5)."""
        ...

    def list_by_ids(
        self, tenant_id: TenantId, unit_id: UnitId, order_ids: frozenset[OrderId]
    ) -> tuple[Order, ...]:
        """Os pedidos com estes ids (L-OR8)."""
        ...

    def list_pending(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[Order, ...]:
        """A fila da cozinha: recebidos, em preparo e prontos (L-OR5)."""
        ...
