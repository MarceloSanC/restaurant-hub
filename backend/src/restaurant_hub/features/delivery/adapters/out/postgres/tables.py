"""Schema PostgreSQL do BC delivery, em SQLAlchemy Core.

As regras dos outros BCs: `MetaData` próprio, `Text` com o limite no domínio, constraint nomeada,
`tenant_id` e `unit_id` opacos, **sem FK** para identity (ADR 3.3.0002).

1. **`couriers`** — os entregadores. `uq_couriers_address` é a âncora da FK composta das entregas.
2. **`deliveries`** — as entregas. A FK do entregador leva o restaurante e a unidade: entrega com
   entregador de outra unidade é irrepresentável; e é `RESTRICT`: entregador com histórico não se
   apaga.
   - As colunas do cliente são anuláveis **só** por causa do prazo de guarda (ADR 12.1.0002).
   - `uq_deliveries_address` é a âncora da FK composta das paradas.
   - As `CHECK` repetem o domínio. O Postgres põe a linha recusada na mensagem de uma `CHECK`, e
     por isso nenhum dado digitado deve depender dela para ser recusado.
3. **`delivery_runs`** — as saídas (Stage 12.3). Entregador da mesma unidade, como na entrega.
4. **`delivery_run_stops`** — as paradas, na ordem de `position`. `active` repete, por parada, se a
   saída está aberta: é o que `uq_delivery_run_stops_active_delivery` precisa para recusar a mesma
   entrega em duas saídas abertas (L-RU3). Nenhum dado do cliente mora aqui. `settled_by` diz se o
   desfecho veio da equipe ou do link do entregador (Stage 12.4).
5. **`courier_links`** — o link do entregador, um por saída (ADR 12.4.0001). Só a impressão digital
   do valor; achá-la é o que diz o restaurante, e por isso ela é única no sistema inteiro.
6. **`delivery_pos_orders`** — que pedido do PDV virou que entrega (Stage 12.5). A chave primária é
   o que impede o mesmo pedido de virar duas (L-PO1). Fica depois que o dado do cliente é apagado:
   é ela que não deixa o pedido voltar.

`request_key`, em `couriers` e em `deliveries`, é a chave do envio que os criou (issue #437): um
UUID sorteado por quem envia, sem nada do cliente. Só a criação a grava.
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
    text,
)

from restaurant_hub.features.delivery.domain.value_objects.delivery_status import (
    DeliveryStatus,
    NotDeliveredReason,
)
from restaurant_hub.features.delivery.domain.value_objects.run_status import RunStatus
from restaurant_hub.features.delivery.domain.value_objects.settled_by import SettledBy

# Somado aos dos outros BCs em `migrations/env.py`.
delivery_metadata = MetaData()


def _in_list(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


# Conjuntos fechados derivados do domínio, nunca repetidos à mão.
_STATUSES = _in_list(tuple(status.value for status in DeliveryStatus))
_REASONS = _in_list(tuple(reason.value for reason in NotDeliveredReason))
_OUTCOMES = _in_list(tuple(status.value for status in DeliveryStatus if status.is_finished))
_RUN_STATUSES = _in_list(tuple(status.value for status in RunStatus))
_SETTLERS = _in_list(tuple(settler.value for settler in SettledBy))

# O repositório a reconhece pelo nome (L-RU3).
ACTIVE_DELIVERY_INDEX = "uq_delivery_run_stops_active_delivery"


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
    Column("request_key", Text, nullable=True),
    PrimaryKeyConstraint("id", name="pk_couriers"),
    UniqueConstraint("tenant_id", "unit_id", "id", name="uq_couriers_address"),
    CheckConstraint("version >= 1", name="ck_couriers_version_positive"),
    # A chave do envio (L-CO4), só de quem a mandou.
    Index(
        "uq_couriers_request",
        "tenant_id",
        "unit_id",
        "request_key",
        unique=True,
        postgresql_where=text("request_key IS NOT NULL"),
    ),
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
    Column("request_key", Text, nullable=True),
    PrimaryKeyConstraint("id", name="pk_deliveries"),
    UniqueConstraint("tenant_id", "unit_id", "id", name="uq_deliveries_address"),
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
    # A chave do envio (L-DE7), só de quem a mandou.
    Index(
        "uq_deliveries_request",
        "tenant_id",
        "unit_id",
        "request_key",
        unique=True,
        postgresql_where=text("request_key IS NOT NULL"),
    ),
)


delivery_runs = Table(
    "delivery_runs",
    delivery_metadata,
    Column("id", Text, nullable=False),
    Column("tenant_id", Text, nullable=False),
    Column("unit_id", Text, nullable=False),
    Column("courier_id", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("created_at", TIMESTAMP(timezone=True), nullable=False),
    Column("departed_at", TIMESTAMP(timezone=True), nullable=True),
    Column("finished_at", TIMESTAMP(timezone=True), nullable=True),
    Column("version", Integer, nullable=False),
    PrimaryKeyConstraint("id", name="pk_delivery_runs"),
    UniqueConstraint("tenant_id", "unit_id", "id", name="uq_delivery_runs_address"),
    ForeignKeyConstraint(
        ["tenant_id", "unit_id", "courier_id"],
        ["couriers.tenant_id", "couriers.unit_id", "couriers.id"],
        name="fk_delivery_runs_courier",
        ondelete="RESTRICT",
    ),
    CheckConstraint("version >= 1", name="ck_delivery_runs_version_positive"),
    CheckConstraint(f"status IN ({_RUN_STATUSES})", name="ck_delivery_runs_status_known"),
    CheckConstraint(
        "(status IN ('en_route', 'finished')) = (departed_at IS NOT NULL)",
        name="ck_delivery_runs_departed_iff_left",
    ),
    CheckConstraint(
        "(status IN ('finished', 'cancelled')) = (finished_at IS NOT NULL)",
        name="ck_delivery_runs_finished_iff_closed",
    ),
    # A lista do dia, como a das entregas.
    Index("ix_delivery_runs_unit_created", "tenant_id", "unit_id", "created_at"),
)


delivery_run_stops = Table(
    "delivery_run_stops",
    delivery_metadata,
    Column("tenant_id", Text, nullable=False),
    Column("unit_id", Text, nullable=False),
    Column("run_id", Text, nullable=False),
    Column("position", Integer, nullable=False),
    Column("delivery_id", Text, nullable=False),
    Column("active", Boolean, nullable=False),
    Column("outcome", Text, nullable=True),
    Column("not_delivered_reason", Text, nullable=True),
    Column("finished_at", TIMESTAMP(timezone=True), nullable=True),
    Column("settled_by", Text, nullable=True),
    PrimaryKeyConstraint("run_id", "position", name="pk_delivery_run_stops"),
    UniqueConstraint("run_id", "delivery_id", name="uq_delivery_run_stops_delivery"),
    ForeignKeyConstraint(
        ["tenant_id", "unit_id", "run_id"],
        ["delivery_runs.tenant_id", "delivery_runs.unit_id", "delivery_runs.id"],
        name="fk_delivery_run_stops_run",
        ondelete="RESTRICT",
    ),
    ForeignKeyConstraint(
        ["tenant_id", "unit_id", "delivery_id"],
        ["deliveries.tenant_id", "deliveries.unit_id", "deliveries.id"],
        name="fk_delivery_run_stops_delivery",
        ondelete="RESTRICT",
    ),
    CheckConstraint("position >= 1", name="ck_delivery_run_stops_position_positive"),
    CheckConstraint(f"outcome IN ({_OUTCOMES})", name="ck_delivery_run_stops_outcome_known"),
    CheckConstraint(
        f"not_delivered_reason IN ({_REASONS})", name="ck_delivery_run_stops_reason_known"
    ),
    CheckConstraint(
        "(outcome IS NULL) = (finished_at IS NULL)",
        name="ck_delivery_run_stops_finished_iff_outcome",
    ),
    CheckConstraint(
        "(outcome IS NOT DISTINCT FROM 'not_delivered') = (not_delivered_reason IS NOT NULL)",
        name="ck_delivery_run_stops_reason_iff_not_delivered",
    ),
    CheckConstraint(f"settled_by IN ({_SETTLERS})", name="ck_delivery_run_stops_settled_by_known"),
    CheckConstraint(
        "(outcome IS NULL) = (settled_by IS NULL)",
        name="ck_delivery_run_stops_settled_by_iff_outcome",
    ),
    Index(ACTIVE_DELIVERY_INDEX, "delivery_id", unique=True, postgresql_where=text("active")),
)


courier_links = Table(
    "courier_links",
    delivery_metadata,
    Column("run_id", Text, nullable=False),
    Column("tenant_id", Text, nullable=False),
    Column("unit_id", Text, nullable=False),
    Column("courier_id", Text, nullable=False),
    Column("fingerprint", Text, nullable=False),
    Column("issued_at", TIMESTAMP(timezone=True), nullable=False),
    PrimaryKeyConstraint("run_id", name="pk_courier_links"),
    UniqueConstraint("fingerprint", name="uq_courier_links_fingerprint"),
    ForeignKeyConstraint(
        ["tenant_id", "unit_id", "run_id"],
        ["delivery_runs.tenant_id", "delivery_runs.unit_id", "delivery_runs.id"],
        name="fk_courier_links_run",
        ondelete="RESTRICT",
    ),
    # Só o resumo cabe: gravar o próprio valor do link é recusado.
    CheckConstraint("fingerprint ~ '^[0-9a-f]{64}$'", name="ck_courier_links_fingerprint_digest"),
)


# Stage 12.5 — os pedidos trazidos do PDV.
delivery_pos_orders = Table(
    "delivery_pos_orders",
    delivery_metadata,
    Column("tenant_id", Text, nullable=False),
    Column("unit_id", Text, nullable=False),
    Column("order_id", Text, nullable=False),
    Column("delivery_id", Text, nullable=False),
    Column("cancellation_seen", Boolean, nullable=False),
    PrimaryKeyConstraint("tenant_id", "unit_id", "order_id", name="pk_delivery_pos_orders"),
    UniqueConstraint("delivery_id", name="uq_delivery_pos_orders_delivery"),
    ForeignKeyConstraint(
        ["tenant_id", "unit_id", "delivery_id"],
        ["deliveries.tenant_id", "deliveries.unit_id", "deliveries.id"],
        name="fk_delivery_pos_orders_delivery",
        ondelete="RESTRICT",
    ),
    CheckConstraint("order_id <> ''", name="ck_delivery_pos_orders_order_id_not_empty"),
)
