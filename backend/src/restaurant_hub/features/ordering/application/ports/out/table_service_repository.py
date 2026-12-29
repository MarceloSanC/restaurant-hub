"""Port de saída: os atendimentos das mesas.

**As leis** (suíte de contrato, contra o fake e o Postgres):

- **L-TS1** — uma mesa tem no máximo um atendimento aberto, **também sob concorrência**: de duas
  aberturas simultâneas, uma grava e a outra é recusada.
- **L-TS2** — `open` lê a mesa, decide e grava como uma operação: a mesa que `decide` recebe não é
  desativada no meio.
- **L-TS3** — `close` conta os pedidos pendentes, decide e grava como uma operação: nenhum pedido
  entra entre a contagem e o encerramento.
- **L-TS4** — toda leitura e escrita é da unidade e do restaurante pedidos.
- **L-TS5** — em `open` e `close`, se `decide` levanta, nada é gravado e a exceção sai crua.
- **L-TS6** — `find_open_by_table` traz só o aberto: encerrado o atendimento, a mesa não tem nenhum
  até o próximo.
"""

from collections.abc import Callable
from typing import Protocol

from restaurant_hub.features.ordering.domain.entities.dining_table import DiningTable
from restaurant_hub.features.ordering.domain.entities.table_service import TableService
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    DiningTableId,
    TableServiceId,
    TenantId,
    UnitId,
)


class TableServiceRepository(Protocol):
    """Persistência de `TableService`."""

    def open(
        self,
        tenant_id: TenantId,
        unit_id: UnitId,
        table_id: DiningTableId,
        decide: Callable[[DiningTable], TableService],
    ) -> TableService:
        """Grava o atendimento que `decide(mesa)` devolver (L-TS1, L-TS2).

        Raises:
            DiningTableNotFoundError: a unidade não tem esta mesa.
            TableAlreadyOpenError: a mesa já tem atendimento aberto.
        """
        ...

    def close(
        self,
        tenant_id: TenantId,
        unit_id: UnitId,
        service_id: TableServiceId,
        decide: Callable[[TableService, int], TableService],
    ) -> TableService:
        """Grava o encerramento que `decide(atendimento, pendentes)` devolver (L-TS3).

        Raises:
            TableServiceNotFoundError: a unidade não tem este atendimento.
        """
        ...

    def find_by_id(
        self, tenant_id: TenantId, unit_id: UnitId, service_id: TableServiceId
    ) -> TableService | None:
        """O atendimento da unidade, aberto ou encerrado, ou `None` (L-TS4)."""
        ...

    def find_open_by_table(
        self, tenant_id: TenantId, unit_id: UnitId, table_id: DiningTableId
    ) -> TableService | None:
        """O atendimento aberto na mesa, ou `None` (L-TS4, L-TS6)."""
        ...

    def list_open(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[TableService, ...]:
        """Os atendimentos abertos da unidade, um por mesa no máximo."""
        ...
