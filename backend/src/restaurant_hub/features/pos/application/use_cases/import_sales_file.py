"""Use case: gravar a venda diária de um arquivo (Stage 10.1)."""

from collections import defaultdict
from datetime import date

from restaurant_hub.features.pos.application.dtos.commands import ImportSalesFileCommand
from restaurant_hub.features.pos.application.dtos.results import (
    ImportedDayResult,
    ImportSalesFileResult,
)
from restaurant_hub.features.pos.application.ports.out.access_guard import (
    PERMISSION_MANAGE_SALES,
    AccessGuard,
)
from restaurant_hub.features.pos.application.ports.out.sales_day_repository import (
    SalesDayRepository,
)
from restaurant_hub.features.pos.application.use_cases._sales_file import read_sales_file
from restaurant_hub.features.pos.domain.entities.sales_day import SalesDay, SalesSource
from restaurant_hub.features.pos.domain.value_objects.sold_product import SoldProduct
from restaurant_hub.shared.application.ports.out.clock import Clock


class ImportSalesFileUseCase:
    """Lê o arquivo inteiro e só então grava: cada dia que ele traz substitui o que havia."""

    def __init__(self, sales: SalesDayRepository, clock: Clock, guard: AccessGuard) -> None:
        self._sales = sales
        self._clock = clock
        self._guard = guard

    def execute(self, command: ImportSalesFileCommand) -> ImportSalesFileResult:
        """Grava os dias do arquivo e diz quais foram substituídos.

        Raises:
            SalesFileRejectedError: há defeito no arquivo; nada foi gravado.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        scope = self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_SALES,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        now = self._clock.now()
        products: defaultdict[date, list[SoldProduct]] = defaultdict(list)
        for row in read_sales_file(command.content, now):
            products[row.day].append(row.product)
        days = [
            SalesDay(day, SalesSource.FILE, scope.user_id, now, tuple(products[day]))
            for day in sorted(products)
        ]
        replaced = self._sales.replace_days(command.tenant_id, command.unit_id, days)
        return ImportSalesFileResult(
            days=tuple(
                ImportedDayResult(
                    day=sales.day,
                    replaced=sales.day in replaced,
                    product_count=len(sales.products),
                    amount=sales.amount,
                )
                for sales in days
            )
        )
