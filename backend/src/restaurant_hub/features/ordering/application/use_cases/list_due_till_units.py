"""Use case: as unidades com pedido por enviar ao caixa, para o comando agendado (Stage 11.5).

**Sem ator e sem autorização, por exclusão registrada** (ADR 0.0.0020 §5, ADR 11.5.0001 §6): o
comando precisa saber quais restaurantes existem antes de pedir o ator de cada um. Devolve só
endereços e não tem rota; ler e enviar os pedidos de cada unidade é autorizado.
"""

from restaurant_hub.features.ordering.application.dtos.results import DueUnitResult
from restaurant_hub.features.ordering.application.ports.out.till_submission_repository import (
    TillSubmissionRepository,
)
from restaurant_hub.shared.application.ports.out.clock import Clock


class ListDueTillUnitsUseCase:
    """As unidades com envio na hora, de todos os restaurantes."""

    def __init__(self, submissions: TillSubmissionRepository, clock: Clock) -> None:
        self._submissions = submissions
        self._clock = clock

    def execute(self) -> tuple[DueUnitResult, ...]:
        """Em ordem de restaurante e unidade."""
        return tuple(
            DueUnitResult(unit.tenant_id, unit.unit_id)
            for unit in self._submissions.list_due_units(self._clock.now())
        )
