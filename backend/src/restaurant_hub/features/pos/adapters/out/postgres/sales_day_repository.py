"""Adapter Postgres de `SalesDayRepository` — L-SD1 a L-SD7 (ADR 10.1.0001).

**Gravar é uma transação com a venda da unidade travada** (`pg_advisory_xact_lock`, a forma do
ADR 4.4.0003). O lock vem antes de olhar o que existe: em `READ COMMITTED`, a leitura seguinte já
vê o que o envio anterior comitou. Ele é da unidade, e não de cada dia, porque um arquivo traz
vários dias, e dois envios que travassem dias em comum em ordens diferentes se esperariam para
sempre. Um escritor que o contornasse não somaria em silêncio: a PK recusa o dia repetido.

**Ler é uma consulta só**, e em `READ COMMITTED` cada consulta tem o seu retrato: quem lê durante
uma substituição vê o dia de antes ou o de depois, inteiro.
"""

from collections.abc import Sequence
from datetime import UTC, date
from decimal import Decimal

from sqlalchemy import Engine, Executable, FromClause, func, select

from restaurant_hub.features.pos.adapters.out.postgres import mappers
from restaurant_hub.features.pos.adapters.out.postgres.tables import (
    sales_day_products,
    sales_days,
)
from restaurant_hub.features.pos.application.ports.out.sales_day_repository import SalesDayTotal
from restaurant_hub.features.pos.domain.entities.sales_day import SalesDay, SalesSource
from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId, UnitId

# "Unit separator": impede que endereços diferentes colidam por concatenação. O prefixo separa
# estes locks dos de outros módulos, que usam o mesmo espaço de chaves.
_LOCK_KEY_SEPARATOR = "\x1f"
_LOCK_KEY_PREFIX = "sales"

# O dia sem venda soma `0`, sem casas; a escala do dinheiro é sempre a mesma.
_CENTS = Decimal("0.01")


def unit_lock_statement(tenant_id: TenantId, unit_id: UnitId) -> Executable:
    """O lock transacional da venda da unidade."""
    key = _LOCK_KEY_SEPARATOR.join((_LOCK_KEY_PREFIX, tenant_id, unit_id))
    return select(func.pg_advisory_xact_lock(func.hashtextextended(key, 0)))


def _days_with_products() -> FromClause:
    return sales_days.outerjoin(sales_day_products)


class PostgresSalesDayRepository:
    """Implementação PostgreSQL do port `SalesDayRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def replace_days(
        self, tenant_id: TenantId, unit_id: UnitId, days: Sequence[SalesDay]
    ) -> frozenset[date]:
        """L-SD1 a L-SD5 — trava, apaga os dias que existem e grava os novos."""
        if not days:
            return frozenset()
        with self._engine.begin() as connection:
            connection.execute(unit_lock_statement(tenant_id, unit_id))
            replaced = connection.scalars(
                sales_days.delete()
                .where(
                    sales_days.c.tenant_id == tenant_id,
                    sales_days.c.unit_id == unit_id,
                    sales_days.c.day.in_([sales.day for sales in days]),
                )
                .returning(sales_days.c.day)
            ).all()
            connection.execute(
                sales_days.insert(),
                [mappers.day_to_row(tenant_id, unit_id, sales) for sales in days],
            )
            products = [
                row for sales in days for row in mappers.products_to_rows(tenant_id, unit_id, sales)
            ]
            if products:
                connection.execute(sales_day_products.insert(), products)
        return frozenset(replaced)

    def find_day(self, tenant_id: TenantId, unit_id: UnitId, day: date) -> SalesDay | None:
        """L-SD6 — colação `C` no código, como nas listagens dos outros BCs (ADR 3.3.0003)."""
        products = sales_day_products.c
        with self._engine.connect() as connection:
            rows = connection.execute(
                select(
                    sales_days,
                    products.product_code,
                    products.product_name,
                    products.quantity,
                    products.amount,
                )
                .select_from(_days_with_products())
                .where(
                    sales_days.c.tenant_id == tenant_id,
                    sales_days.c.unit_id == unit_id,
                    sales_days.c.day == day,
                )
                .order_by(products.product_code.collate("C"))
            ).all()
        return mappers.rows_to_day(rows) if rows else None

    def list_totals(
        self, tenant_id: TenantId, unit_id: UnitId, first: date, last: date
    ) -> tuple[SalesDayTotal, ...]:
        """L-SD7."""
        products = sales_day_products.c
        with self._engine.connect() as connection:
            rows = connection.execute(
                select(
                    sales_days.c.day,
                    sales_days.c.source,
                    sales_days.c.imported_at,
                    func.count(products.product_code).label("product_count"),
                    func.coalesce(func.sum(products.amount), 0).label("amount"),
                )
                .select_from(_days_with_products())
                .where(
                    sales_days.c.tenant_id == tenant_id,
                    sales_days.c.unit_id == unit_id,
                    sales_days.c.day.between(first, last),
                )
                .group_by(sales_days.c.tenant_id, sales_days.c.unit_id, sales_days.c.day)
                .order_by(sales_days.c.day)
            ).all()
        return tuple(
            SalesDayTotal(
                day=row.day,
                source=SalesSource(row.source),
                imported_at=row.imported_at.astimezone(UTC),
                product_count=row.product_count,
                amount=row.amount.quantize(_CENTS),
            )
            for row in rows
        )
