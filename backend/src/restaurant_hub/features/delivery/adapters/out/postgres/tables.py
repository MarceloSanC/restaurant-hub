"""Schema PostgreSQL do BC delivery, em SQLAlchemy Core.

As regras dos outros BCs: `MetaData` próprio, `Text` com o limite no domínio, constraint nomeada,
`tenant_id` e `unit_id` opacos, **sem FK** para identity (ADR 3.3.0002).

1. **`couriers`** — os entregadores. `uq_couriers_address` é a âncora da FK composta das entregas.
2. **`deliveries`** — as entregas. A FK do entregador leva o restaurante e a unidade: entrega com
   entregador de outra unidade é irrepresentável; e é `RESTRICT`: entregador com histórico não se
   apaga.
   - As colunas do cliente são anuláveis **só** por causa do prazo de guarda (ADR 12.1.0002).
   - As `CHECK` repetem o domínio. O Postgres põe a linha recusada na mensagem de uma `CHECK`, e
     por isso nenhum dado digitado deve depender dela para ser recusado.
"""

from sqlalchemy import (
    TIMESTAMP,
    Boolean,
    CheckConstraint,
    Column,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    Numeric,
    PrimaryKeyConstraint,
    Table,
    Text,
    UniqueConstraint,
)

from restaurant_hub.features.delivery.domain.value_objects.delivery_status import (
    DeliveryStatus,
    NotDeliveredReason,
)

# Somado aos dos outros BCs em `migrations/env.py`.
delivery_metadata = MetaData()


def _in_list(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


# Conjuntos fechados derivados do domínio, nunca repetidos à mão.
_STATUSES = _in_list(tuple(status.value for status in DeliveryStatus))
_REASONS = _in_list(tuple(reason.value for reason in NotDeliveredReason))


couriers = Table(
    "couriers",
    delivery_metadata,
    Column("id", Text, nullable=False),
    Column("tenant_id", Text, nullable=False),
    Column("unit_id", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("phone", Text, nullable=False),
    Column("active", Boolean, nullable=False),
    Column("version", Integer, nullable=False),
    PrimaryKeyConstraint("id", name="pk_couriers"),
    UniqueConstraint("tenant_id", "unit_id", "id", name="uq_couriers_address"),
    CheckConstraint("version >= 1", name="ck_couriers_version_positive"),
)


deliveries = Table(
    "deliveries",
    delivery_metadata,
    Column("id", Text, nullable=False),
    Column("tenant_id", Text, nullable=False),
    Column("unit_id", Text, nullable=False),
    Column("customer_name", Text, nullable=True),
    Column("customer_address", Text, nullable=True),
    Column("customer_phone", Text, nullable=True),
    Column("amount_due", Numeric(10, 2), nullable=False),
    Column("note", Text, nullable=True),
    Column("status", Text, nullable=False),
    Column("courier_id", Text, nullable=True),
    Column("not_delivered_reason", Text, nullable=True),
    Column("created_at", TIMESTAMP(timezone=True), nullable=False),
    Column("dispatched_at", TIMESTAMP(timezone=True), nullable=True),
    Column("finished_at", TIMESTAMP(timezone=True), nullable=True),
    Column("version", Integer, nullable=False),
    PrimaryKeyConstraint("id", name="pk_deliveries"),
    ForeignKeyConstraint(
        ["tenant_id", "unit_id", "courier_id"],
        ["couriers.tenant_id", "couriers.unit_id", "couriers.id"],
        name="fk_deliveries_courier",
        ondelete="RESTRICT",
    ),
    CheckConstraint("version >= 1", name="ck_deliveries_version_positive"),
    CheckConstraint("amount_due >= 0", name="ck_deliveries_amount_due_not_negative"),
    CheckConstraint(f"status IN ({_STATUSES})", name="ck_deliveries_status_known"),
    CheckConstraint(f"not_delivered_reason IN ({_REASONS})", name="ck_deliveries_reason_known"),
    CheckConstraint(
        "(customer_name IS NULL) = (customer_address IS NULL) AND (customer_name IS NOT NULL "
        "OR (customer_phone IS NULL AND note IS NULL))",
        name="ck_deliveries_customer_whole_or_erased",
    ),
    CheckConstraint(
        "(courier_id IS NULL) = (dispatched_at IS NULL)",
        name="ck_deliveries_courier_iff_dispatched",
    ),
    CheckConstraint(
        "CASE status WHEN 'pending' THEN courier_id IS NULL "
        "WHEN 'not_delivered' THEN true ELSE courier_id IS NOT NULL END",
        name="ck_deliveries_courier_matches_status",
    ),
    CheckConstraint(
        "(status IN ('delivered', 'not_delivered')) = (finished_at IS NOT NULL)",
        name="ck_deliveries_finished_iff_final",
    ),
    CheckConstraint(
        "(status = 'not_delivered') = (not_delivered_reason IS NOT NULL)",
        name="ck_deliveries_reason_iff_not_delivered",
    ),
    # A lista do dia: a unidade e o intervalo da criação.
    Index("ix_deliveries_unit_created", "tenant_id", "unit_id", "created_at"),
)
