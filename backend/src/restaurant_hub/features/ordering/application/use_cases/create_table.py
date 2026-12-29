"""Use case: cadastrar uma mesa (Stage 11.1)."""

from restaurant_hub.features.ordering.application.dtos.commands import CreateTableCommand
from restaurant_hub.features.ordering.application.dtos.results import (
    DiningTableResult,
    to_table_result,
)
from restaurant_hub.features.ordering.application.ports.out.access_guard import (
    PERMISSION_MANAGE_TABLES,
    AccessGuard,
)
from restaurant_hub.features.ordering.application.ports.out.dining_table_repository import (
    DiningTableRepository,
)
from restaurant_hub.features.ordering.application.ports.out.table_code_generator import (
    TableCodeGenerator,
)
from restaurant_hub.features.ordering.domain.entities.dining_table import DiningTable
from restaurant_hub.features.ordering.domain.value_objects.identifiers import DiningTableId
from restaurant_hub.shared.application.ports.out.id_generator import IdGenerator


class CreateTableUseCase:
    """Cadastra a mesa, ativa e já com o código do QR code."""

    def __init__(
        self,
        tables: DiningTableRepository,
        codes: TableCodeGenerator,
        ids: IdGenerator,
        guard: AccessGuard,
    ) -> None:
        self._tables = tables
        self._codes = codes
        self._ids = ids
        self._guard = guard

    def execute(self, command: CreateTableCommand) -> DiningTableResult:
        """Cadastra e devolve a mesa.

        Raises:
            InvalidTableNameError: nome vazio, longo demais ou não gravável.
            DuplicateTableNameError: a unidade já tem mesa com este nome.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_TABLES,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        table = DiningTable(
            id=DiningTableId(str(self._ids.next_id())),
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
            name=command.name,
            code=self._codes.next_code(),
        )
        self._tables.add(table)
        return to_table_result(table)
