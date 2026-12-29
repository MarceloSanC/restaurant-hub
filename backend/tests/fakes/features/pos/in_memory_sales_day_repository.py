"""Fake in-memory de `SalesDayRepository`; obedece L-SD1 a L-SD7 (suíte de contrato)."""

import dataclasses
from collections.abc import Sequence
from datetime import date

from restaurant_hub.features.pos.application.ports.out.sales_day_repository import (
    SalesDayRepository,
    SalesDayTotal,
)
from restaurant_hub.features.pos.domain.entities.sales_day import SalesDay
from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId, UnitId


class InMemorySalesDayRepository:
    """A venda em memória, por restaurante, unidade e dia."""

    def __init__(self) -> None:
        self.stored: dict[tuple[TenantId, UnitId, date], SalesDay] = {}

    def replace_days(
        self, tenant_id: TenantId, unit_id: UnitId, days: Sequence[SalesDay]
    ) -> frozenset[date]:
        # A recusa do dia repetido vem antes de gravar qualquer um (L-SD3).
        if len({sales.day for sales in days}) != len(days):
            raise ValueError("dia repetido no mesmo lote")
        replaced = frozenset(
            sales.day for sales in days if (tenant_id, unit_id, sales.day) in self.stored
        )
        for sales in days:
            # O codepoint de `str` é a ordem da colação `C` do Postgres (L-SD6).
            ordered = tuple(sorted(sales.products, key=lambda product: product.code.value))
            self.stored[tenant_id, unit_id, sales.day] = dataclasses.replace(
                sales, products=ordered
            )
        return replaced

    def find_day(self, tenant_id: TenantId, unit_id: UnitId, day: date) -> SalesDay | None:
        return self.stored.get((tenant_id, unit_id, day))

    def list_totals(
        self, tenant_id: TenantId, unit_id: UnitId, first: date, last: date
    ) -> tuple[SalesDayTotal, ...]:
        mine = [
            sales
            for (tenant, unit, day), sales in self.stored.items()
            if (tenant, unit) == (tenant_id, unit_id) and first <= day <= last
        ]
        return tuple(
            SalesDayTotal(
                day=sales.day,
                source=sales.source,
                imported_at=sales.imported_at,
                product_count=len(sales.products),
                amount=sales.amount,
            )
            for sales in sorted(mine, key=lambda sales: sales.day)
        )


_conforms: SalesDayRepository = InMemorySalesDayRepository()
