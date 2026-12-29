"""Port de saída: as mesas de uma unidade.

**As leis** (suíte de contrato, contra o fake e o Postgres):

- **L-DT1** — `add` insere, nunca sobrescreve; nome repetido na unidade é recusado, inclusive o
  de mesa desativada. O mesmo nome em outra unidade não conta.
- **L-DT2** — toda leitura e escrita é da unidade e do restaurante pedidos: mesa alheia é
  inexistente.
- **L-DT3** — `list_by_unit` traz também as desativadas, em ordem total: nome e, no empate, id,
  ambos por codepoint.
- **L-DT4** — `change` lê a mesa e se ela está ocupada, decide e grava como **uma** operação: duas
  mudanças simultâneas não se apagam, e a mesa não se desativa enquanto alguém a abre. Se `decide`
  levanta, nada é gravado e a exceção sai crua.
- **L-DT5** — `find_by_code` é a única leitura sem restaurante, e é ela que o informa: acha a mesa
  pelo código **atual**, ativa ou não. O código trocado não acha nada.
"""

from collections.abc import Callable
from typing import Protocol

from restaurant_hub.features.ordering.domain.entities.dining_table import DiningTable
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    DiningTableId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.ordering.domain.value_objects.table_code import TableCode


class DiningTableRepository(Protocol):
    """Persistência de `DiningTable`."""

    def add(self, table: DiningTable) -> None:
        """Insere a mesa (L-DT1).

        Raises:
            DuplicateTableNameError: a unidade já tem mesa com este nome.
        """
        ...

    def find_by_id(
        self, tenant_id: TenantId, unit_id: UnitId, table_id: DiningTableId
    ) -> DiningTable | None:
        """A mesa da unidade, ou `None` (L-DT2)."""
        ...

    def find_by_code(self, code: TableCode) -> DiningTable | None:
        """A mesa que tem este código agora, de qualquer restaurante, ou `None` (L-DT5)."""
        ...

    def list_by_unit(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[DiningTable, ...]:
        """As mesas da unidade, em ordem total (L-DT3)."""
        ...

    def change(
        self,
        tenant_id: TenantId,
        unit_id: UnitId,
        table_id: DiningTableId,
        decide: Callable[[DiningTable, bool], DiningTable],
    ) -> DiningTable:
        """Grava o que `decide(mesa, ocupada)` devolver (L-DT4).

        Raises:
            DiningTableNotFoundError: a unidade não tem esta mesa.
            DuplicateTableNameError: outra mesa da unidade tem o nome novo.
        """
        ...
