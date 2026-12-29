"""Use case: trocar o código de uma mesa (Stage 11.1)."""

from restaurant_hub.features.ordering.application.dtos.commands import RotateTableCodeCommand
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


class RotateTableCodeUseCase:
    """Sorteia outro código; o QR code impresso deixa de valer na hora.

    Vale também com atendimento aberto: é quando o código vazou que se troca.
    """

    def __init__(
        self,
        tables: DiningTableRepository,
        codes: TableCodeGenerator,
        guard: AccessGuard,
    ) -> None:
        self._tables = tables
        self._codes = codes
        self._guard = guard

    def execute(self, command: RotateTableCodeCommand) -> DiningTableResult:
        """Grava e devolve a mesa com o código novo.

        Raises:
            DiningTableNotFoundError: a unidade não tem esta mesa.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_TABLES,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        code = self._codes.next_code()
        table = self._tables.change(
            command.tenant_id,
            command.unit_id,
            command.table_id,
            lambda current, _occupied: current.with_code(code),
        )
        return to_table_result(table)
