"""Use case: renomear, desativar ou reativar uma mesa (Stage 11.1)."""

from restaurant_hub.features.ordering.application.dtos.commands import UpdateTableCommand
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


class UpdateTableUseCase:
    """Muda só o que foi informado; mesa com atendimento aberto não se desativa."""

    def __init__(
        self,
        tables: DiningTableRepository,
        guard: AccessGuard,
    ) -> None:
        self._tables = tables
        self._guard = guard

    def execute(self, command: UpdateTableCommand) -> DiningTableResult:
        """Grava e devolve a mesa.

        Raises:
            DiningTableNotFoundError: a unidade não tem esta mesa.
            InvalidTableNameError: nome vazio, longo demais ou não gravável.
            DuplicateTableNameError: outra mesa da unidade tem este nome.
            TableOccupiedError: desativar com atendimento aberto.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_TABLES,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        table = self._tables.change(
            command.tenant_id,
            command.unit_id,
            command.table_id,
            lambda current, occupied: current.edit(
                name=command.name, active=command.active, occupied=occupied
            ),
        )
        return to_table_result(table)
