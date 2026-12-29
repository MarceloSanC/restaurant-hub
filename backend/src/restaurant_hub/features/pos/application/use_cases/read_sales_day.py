"""Use case: a venda de um dia, por produto (Stage 10.1)."""

from restaurant_hub.features.pos.application.dtos.queries import ReadSalesDayQuery
from restaurant_hub.features.pos.application.dtos.results import (
    SalesDayResult,
    to_sales_day_result,
)
from restaurant_hub.features.pos.application.errors import SalesDayNotFoundError
from restaurant_hub.features.pos.application.ports.out.access_guard import (
    PERMISSION_MANAGE_SALES,
    AccessGuard,
)
from restaurant_hub.features.pos.application.ports.out.sales_day_repository import (
    SalesDayRepository,
)


class ReadSalesDayUseCase:
    """O faturamento do dia e o que foi vendido."""

    def __init__(self, sales: SalesDayRepository, guard: AccessGuard) -> None:
        self._sales = sales
        self._guard = guard

    def execute(self, query: ReadSalesDayQuery) -> SalesDayResult:
        """A venda do dia.

        Raises:
            SalesDayNotFoundError: ninguém importou este dia nesta unidade.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            query.actor,
            PERMISSION_MANAGE_SALES,
            tenant_id=query.tenant_id,
            unit_id=query.unit_id,
        )
        sales = self._sales.find_day(query.tenant_id, query.unit_id, query.day)
        if sales is None:
            raise SalesDayNotFoundError(query.day)
        return to_sales_day_result(sales)
