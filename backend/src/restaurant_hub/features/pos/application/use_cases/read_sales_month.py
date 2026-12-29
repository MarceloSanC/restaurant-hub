"""Use case: os totais de um mês (Stage 10.1)."""

from calendar import monthrange
from decimal import Decimal

from restaurant_hub.features.pos.application.dtos.queries import ReadSalesMonthQuery
from restaurant_hub.features.pos.application.dtos.results import (
    SalesMonthResult,
    to_sales_day_total_result,
)
from restaurant_hub.features.pos.application.ports.out.access_guard import (
    PERMISSION_MANAGE_SALES,
    AccessGuard,
)
from restaurant_hub.features.pos.application.ports.out.sales_day_repository import (
    SalesDayRepository,
)


class ReadSalesMonthUseCase:
    """O faturamento do mês e o de cada dia importado."""

    def __init__(self, sales: SalesDayRepository, guard: AccessGuard) -> None:
        self._sales = sales
        self._guard = guard

    def execute(self, query: ReadSalesMonthQuery) -> SalesMonthResult:
        """Os totais; um mês sem importação tem zero dias, e não é erro."""
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            query.actor,
            PERMISSION_MANAGE_SALES,
            tenant_id=query.tenant_id,
            unit_id=query.unit_id,
        )
        first = query.month.replace(day=1)
        last = first.replace(day=monthrange(first.year, first.month)[1])
        totals = self._sales.list_totals(query.tenant_id, query.unit_id, first, last)
        return SalesMonthResult(
            first_day=first,
            amount=sum((total.amount for total in totals), Decimal("0.00")),
            days=tuple(to_sales_day_total_result(total) for total in totals),
        )
