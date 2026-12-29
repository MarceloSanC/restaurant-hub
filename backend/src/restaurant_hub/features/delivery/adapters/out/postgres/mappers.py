"""Domínio ↔ linha das tabelas de delivery; a reidratação passa pelos construtores."""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Row

from restaurant_hub.features.delivery.domain.entities.courier import Courier
from restaurant_hub.features.delivery.domain.entities.courier_link import CourierLink
from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.entities.delivery_run import DeliveryRun, RunStop
from restaurant_hub.features.delivery.domain.value_objects.amount_due import AmountDue
from restaurant_hub.features.delivery.domain.value_objects.customer import Customer
from restaurant_hub.features.delivery.domain.value_objects.delivery_status import (
    DeliveryStatus,
    NotDeliveredReason,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    CourierId,
    DeliveryId,
    RunId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.delivery.domain.value_objects.phone import Phone
from restaurant_hub.features.delivery.domain.value_objects.run_status import RunStatus
from restaurant_hub.features.delivery.domain.value_objects.settled_by import SettledBy


def courier_to_row(courier: Courier) -> dict[str, Any]:
    """`Courier` → colunas de `couriers`."""
    return {
        "id": courier.id,
        "tenant_id": courier.tenant_id,
        "unit_id": courier.unit_id,
        "name": courier.name,
        "phone": courier.phone.value,
        "active": courier.active,
        "version": courier.version,
    }


def row_to_courier(row: Row[Any]) -> Courier:
    """Linha de `couriers` → `Courier`."""
    return Courier(
        id=CourierId(row.id),
        tenant_id=TenantId(row.tenant_id),
        unit_id=UnitId(row.unit_id),
        name=row.name,
        phone=Phone(row.phone),
        active=row.active,
        version=row.version,
    )


def delivery_to_row(delivery: Delivery) -> dict[str, Any]:
    """`Delivery` → colunas de `deliveries`."""
    customer = delivery.customer
    phone = customer.phone if customer is not None else None
    reason = delivery.not_delivered_reason
    return {
        "id": delivery.id,
        "tenant_id": delivery.tenant_id,
        "unit_id": delivery.unit_id,
        "customer_name": customer.name if customer is not None else None,
        "customer_address": customer.address if customer is not None else None,
        "customer_phone": phone.value if phone is not None else None,
        "amount_due": delivery.amount_due.value,
        "note": delivery.note,
        "status": delivery.status.value,
        "courier_id": delivery.courier_id,
        "not_delivered_reason": reason.value if reason is not None else None,
        "created_at": delivery.created_at,
        "dispatched_at": delivery.dispatched_at,
        "finished_at": delivery.finished_at,
        "version": delivery.version,
    }


def row_to_delivery(row: Row[Any]) -> Delivery:
    """Linha de `deliveries` → `Delivery`, com os instantes em UTC."""
    customer = None
    if row.customer_name is not None:
        phone = Phone(row.customer_phone) if row.customer_phone is not None else None
        customer = Customer(row.customer_name, row.customer_address, phone)
    reason = row.not_delivered_reason
    return Delivery(
        id=DeliveryId(row.id),
        tenant_id=TenantId(row.tenant_id),
        unit_id=UnitId(row.unit_id),
        customer=customer,
        amount_due=AmountDue(row.amount_due),
        created_at=row.created_at.astimezone(UTC),
        note=row.note,
        status=DeliveryStatus(row.status),
        courier_id=CourierId(row.courier_id) if row.courier_id is not None else None,
        dispatched_at=_utc(row.dispatched_at),
        finished_at=_utc(row.finished_at),
        not_delivered_reason=NotDeliveredReason(reason) if reason is not None else None,
        version=row.version,
    )


def run_to_row(run: DeliveryRun) -> dict[str, Any]:
    """`DeliveryRun` → colunas de `delivery_runs`, sem as paradas."""
    return {
        "id": run.id,
        "tenant_id": run.tenant_id,
        "unit_id": run.unit_id,
        "courier_id": run.courier_id,
        "status": run.status.value,
        "created_at": run.created_at,
        "departed_at": run.departed_at,
        "finished_at": run.finished_at,
        "version": run.version,
    }


def stops_to_rows(run: DeliveryRun) -> list[dict[str, Any]]:
    """As paradas → linhas de `delivery_run_stops`, com a posição a partir de 1."""
    return [
        {
            "tenant_id": run.tenant_id,
            "unit_id": run.unit_id,
            "run_id": run.id,
            "position": position,
            "delivery_id": stop.delivery_id,
            "active": run.status.is_open,
            "outcome": stop.outcome.value if stop.outcome is not None else None,
            "not_delivered_reason": stop.not_delivered_reason.value
            if stop.not_delivered_reason is not None
            else None,
            "finished_at": stop.finished_at,
            "settled_by": stop.settled_by.value if stop.settled_by is not None else None,
        }
        for position, stop in enumerate(run.stops, start=1)
    ]


def rows_to_run(rows: Sequence[Row[Any]]) -> DeliveryRun:
    """As linhas de uma saída, na ordem das paradas → `DeliveryRun`.

    A saída sem parada vem numa linha só, com `delivery_id` nulo.
    """
    run = rows[0]
    return DeliveryRun(
        id=RunId(run.id),
        tenant_id=TenantId(run.tenant_id),
        unit_id=UnitId(run.unit_id),
        courier_id=CourierId(run.courier_id),
        created_at=run.created_at.astimezone(UTC),
        stops=tuple(_row_to_stop(row) for row in rows if row.delivery_id is not None),
        status=RunStatus(run.status),
        departed_at=_utc(run.departed_at),
        finished_at=_utc(run.finished_at),
        version=run.version,
    )


def _row_to_stop(row: Row[Any]) -> RunStop:
    reason = row.not_delivered_reason
    return RunStop(
        delivery_id=DeliveryId(row.delivery_id),
        outcome=DeliveryStatus(row.outcome) if row.outcome is not None else None,
        not_delivered_reason=NotDeliveredReason(reason) if reason is not None else None,
        finished_at=_utc(row.stop_finished_at),
        settled_by=SettledBy(row.settled_by) if row.settled_by is not None else None,
    )


def courier_link_to_row(link: CourierLink) -> dict[str, Any]:
    """`CourierLink` → colunas de `courier_links`."""
    return {
        "run_id": link.run_id,
        "tenant_id": link.tenant_id,
        "unit_id": link.unit_id,
        "courier_id": link.courier_id,
        "fingerprint": link.fingerprint,
        "issued_at": link.issued_at,
    }


def row_to_courier_link(row: Row[Any]) -> CourierLink:
    """Linha de `courier_links` → `CourierLink`."""
    return CourierLink(
        run_id=RunId(row.run_id),
        tenant_id=TenantId(row.tenant_id),
        unit_id=UnitId(row.unit_id),
        courier_id=CourierId(row.courier_id),
        fingerprint=row.fingerprint,
        issued_at=row.issued_at.astimezone(UTC),
    )


def _utc(instant: datetime | None) -> datetime | None:
    """O psycopg devolve `timestamptz` no fuso da sessão."""
    return instant.astimezone(UTC) if instant is not None else None
