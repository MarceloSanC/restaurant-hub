"""Adapter Postgres de `PosOrderRepository` — L-PO1 a L-PO5 (ADR 12.5.0001).

**Importar é uma transação com a importação da unidade travada** (`pg_advisory_xact_lock`, a forma
do ADR 10.1.0001). O lock vem antes de olhar o que já veio, e a leitura seguinte vê o que a
importação anterior confirmou. Quem o contornasse não duplicaria: a chave primária recusa o pedido.

Ele não segura as pessoas que mexem nas entregas. Por isso as de pedido cancelado são travadas por
id, todas antes de qualquer saída, na ordem de `delivery_run_repository`.
"""

from collections.abc import Callable, Collection, Sequence

from sqlalchemy import Connection, Engine, Executable, func, select

from restaurant_hub.features.delivery.adapters.out.postgres import mappers
from restaurant_hub.features.delivery.adapters.out.postgres.delivery_run_repository import (
    write_closed_delivery,
)
from restaurant_hub.features.delivery.adapters.out.postgres.storage_errors import (
    without_row_data,
)
from restaurant_hub.features.delivery.adapters.out.postgres.tables import (
    deliveries,
    delivery_pos_orders,
)
from restaurant_hub.features.delivery.application.ports.out.pos_order_repository import (
    ArrivedOrder,
    ImportOutcome,
)
from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.value_objects.identifiers import TenantId, UnitId
from restaurant_hub.features.delivery.domain.value_objects.settled_by import SettledBy

# "Unit separator" e prefixo próprio, como nos outros locks de unidade (ADR 10.1.0001).
_LOCK_KEY_SEPARATOR = "\x1f"
_LOCK_KEY_PREFIX = "delivery-pos-import"


def import_lock_statement(tenant_id: TenantId, unit_id: UnitId) -> Executable:
    """A trava das importações da unidade; o teste de concorrência a segura."""
    key = _LOCK_KEY_SEPARATOR.join((_LOCK_KEY_PREFIX, tenant_id, unit_id))
    return select(func.pg_advisory_xact_lock(func.hashtextextended(key, 0)))


class PostgresPosOrderRepository:
    """Implementação PostgreSQL do port `PosOrderRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def list_known(
        self, tenant_id: TenantId, unit_id: UnitId, order_ids: Collection[str]
    ) -> frozenset[str]:
        """L-PO1 e L-PO4."""
        with self._engine.connect() as connection:
            return _known(connection, tenant_id, unit_id, order_ids)

    def apply_import(
        self,
        tenant_id: TenantId,
        unit_id: UnitId,
        arrived: Sequence[ArrivedOrder],
        cancelled_order_ids: Collection[str],
        cancel: Callable[[Delivery], Delivery | None],
    ) -> ImportOutcome:
        """L-PO1 a L-PO3."""

        def write() -> ImportOutcome:
            with self._engine.begin() as connection:
                connection.execute(import_lock_statement(tenant_id, unit_id))
                imported = _insert_new(connection, tenant_id, unit_id, arrived)
                closed, untouched = _cancel(
                    connection, tenant_id, unit_id, cancelled_order_ids, cancel
                )
            return ImportOutcome(imported, closed, untouched)

        return without_row_data("importar pedidos do PDV", write)


def _known(
    connection: Connection, tenant_id: TenantId, unit_id: UnitId, order_ids: Collection[str]
) -> frozenset[str]:
    if not order_ids:
        return frozenset()
    links = delivery_pos_orders.c
    return frozenset(
        connection.scalars(
            select(links.order_id).where(
                links.tenant_id == tenant_id,
                links.unit_id == unit_id,
                links.order_id.in_(order_ids),
            )
        )
    )


def _insert_new(
    connection: Connection, tenant_id: TenantId, unit_id: UnitId, arrived: Sequence[ArrivedOrder]
) -> tuple[Delivery, ...]:
    known = _known(connection, tenant_id, unit_id, [item.order_id for item in arrived])
    new = [item for item in arrived if item.order_id not in known]
    if new:
        connection.execute(
            deliveries.insert(), [mappers.delivery_to_row(item.delivery) for item in new]
        )
        connection.execute(
            delivery_pos_orders.insert(),
            [
                {
                    "tenant_id": tenant_id,
                    "unit_id": unit_id,
                    "order_id": item.order_id,
                    "delivery_id": item.delivery.id,
                    "cancellation_seen": False,
                }
                for item in new
            ],
        )
    return tuple(item.delivery for item in new)


def _cancel(
    connection: Connection,
    tenant_id: TenantId,
    unit_id: UnitId,
    order_ids: Collection[str],
    cancel: Callable[[Delivery], Delivery | None],
) -> tuple[tuple[Delivery, ...], tuple[Delivery, ...]]:
    """As encerradas agora e as em que não se mexeu."""
    if not order_ids:
        return (), ()
    links = delivery_pos_orders.c
    seen = {
        row.delivery_id: row.cancellation_seen
        for row in connection.execute(
            select(links.delivery_id, links.cancellation_seen).where(
                links.tenant_id == tenant_id,
                links.unit_id == unit_id,
                links.order_id.in_(order_ids),
            )
        )
    }
    locked = connection.execute(
        select(deliveries)
        .where(deliveries.c.id.in_(seen))
        .order_by(deliveries.c.id)
        .with_for_update(key_share=True)
    ).all()
    closed: list[Delivery] = []
    untouched: list[Delivery] = []
    for delivery in map(mappers.row_to_delivery, locked):
        changed = None if seen[delivery.id] else cancel(delivery)
        if changed is None:
            untouched.append(delivery)
            continue
        _close(connection, changed)
        closed.append(changed)
    # Também a que já tinha saído: voltando a pendente numa nova tentativa, não é encerrada (L-PO3).
    connection.execute(
        delivery_pos_orders.update()
        .where(links.delivery_id.in_(seen), links.cancellation_seen.is_(False))
        .values(cancellation_seen=True)
    )
    return tuple(closed), tuple(untouched)


def _close(connection: Connection, ended: Delivery) -> None:
    write_closed_delivery(connection, ended, lambda run: run.record(ended, SettledBy.TEAM))
