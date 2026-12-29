"""Entregador e entregas de exemplo, para os testes do BC delivery."""

from datetime import UTC, datetime
from decimal import Decimal

from restaurant_hub.features.delivery.domain.entities.courier import Courier
from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.entities.delivery_run import DeliveryRun
from restaurant_hub.features.delivery.domain.value_objects.amount_due import AmountDue
from restaurant_hub.features.delivery.domain.value_objects.customer import Customer
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    CourierId,
    DeliveryId,
    RunId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.delivery.domain.value_objects.phone import Phone

T1, T2 = TenantId("t1"), TenantId("t2")
U1, U2 = UnitId("u1"), UnitId("u2")
CREATED = datetime(2026, 12, 28, 21, 30, 15, 123456, tzinfo=UTC)
LEFT = datetime(2026, 12, 28, 21, 45, tzinfo=UTC)
ENDED = datetime(2026, 12, 28, 22, 5, tzinfo=UTC)
CUSTOMER = Customer("Maria Souza", "Rua das Flores, 10", Phone("(11) 98888-7777"))


def courier(
    id_: str = "c1",
    *,
    name: str = "João",
    unit: UnitId = U1,
    tenant: TenantId = T1,
    active: bool = True,
) -> Courier:
    return Courier(CourierId(id_), tenant, unit, name, Phone("11 97777-6666"), active)


def delivery(
    id_: str = "d1",
    *,
    unit: UnitId = U1,
    tenant: TenantId = T1,
    created_at: datetime = CREATED,
) -> Delivery:
    return Delivery(
        id=DeliveryId(id_),
        tenant_id=tenant,
        unit_id=unit,
        customer=CUSTOMER,
        amount_due=AmountDue(Decimal("45.90")),
        created_at=created_at,
        note="Portão azul",
    )


def run(
    *delivery_ids: str,
    id_: str = "r1",
    by: Courier | None = None,
    created_at: datetime = CREATED,
) -> DeliveryRun:
    """Uma saída em montagem; sem ids, com `d1` e `d2`."""
    ids = [DeliveryId(item) for item in delivery_ids or ("d1", "d2")]
    return DeliveryRun.plan(RunId(id_), by or courier(), ids, created_at)
