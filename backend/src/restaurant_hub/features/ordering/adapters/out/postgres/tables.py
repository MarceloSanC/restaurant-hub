"""Schema PostgreSQL do BC ordering, em SQLAlchemy Core — a fonte única dele.

As migrations `0017_ordering` e `0030_order_request_key` são o registro congelado. Quatro tabelas:

1. **`dining_tables`** — as mesas. O código é único no sistema inteiro, e não por unidade: é por
   ele, sem saber o restaurante, que a rota sem login acha a mesa (ADR 11.4.0001).
2. **`table_services`** — os atendimentos. `uq_table_services_open_table` é um índice único
   **parcial**, só sobre os abertos: é ele que garante um atendimento aberto por mesa, também contra
   escritor que contorne o lock (ADR 11.2.0001 §1).
3. **`orders`** — os pedidos. A FK leva a mesa junto com o atendimento, então pedido de um
   atendimento com a mesa de outro é irrepresentável. `ix_orders_pending` é a fila da
   cozinha, e só guarda os pendentes: ela não cresce com o histórico.
   `uq_orders_service_request` impede o envio repetido do cliente de virar outro pedido
   (ADR 11.4.0001 §3).
4. **`order_items`** — os itens, com nome e preço copiados, na ordem do pedido.

As FKs entre as três primeiras levam `tenant_id` e `unit_id` (ADR 3.3.0001). Nenhuma atravessa o
bounded context (ADR 3.3.0002): restaurante, unidade, conta e produto são texto opaco. As `CHECK`
repetem o que uma linha sozinha permite conferir.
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

from restaurant_hub.features.ordering.domain.value_objects.order_author import AuthorKind
from restaurant_hub.features.ordering.domain.value_objects.order_status import (
    PENDING_STATUSES,
    OrderStatus,
)

# `MetaData` próprio do BC, somado aos outros em `migrations/env.py`.
ordering_metadata = MetaData()


def _in_list(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


# Conjuntos fechados derivados do domínio, nunca repetidos à mão.
_STATUSES = _in_list(tuple(status.value for status in OrderStatus))
_PENDING = _in_list(tuple(status.value for status in PENDING_STATUSES))
_AUTHORS = _in_list(tuple(kind.value for kind in AuthorKind))

# Nomes que o tradutor de integridade e os testes citam.
UQ_DINING_TABLES_UNIT_NAME = "uq_dining_tables_unit_name"
UQ_TABLE_SERVICES_OPEN_TABLE = "uq_table_services_open_table"


dining_tables = Table(
    "dining_tables",
    ordering_metadata,
    Column("id", Text, nullable=False),
    Column("tenant_id", Text, nullable=False),
    Column("unit_id", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("code", Text, nullable=False),
    Column("active", Boolean, nullable=False),
    PrimaryKeyConstraint("id", name="pk_dining_tables"),
    # Âncora da FK composta dos atendimentos.
    UniqueConstraint("tenant_id", "unit_id", "id", name="uq_dining_tables_unit_id"),
    UniqueConstraint("tenant_id", "unit_id", "name", name=UQ_DINING_TABLES_UNIT_NAME),
    UniqueConstraint("code", name="uq_dining_tables_code"),
)


table_services = Table(
    "table_services",
    ordering_metadata,
    Column("id", Text, nullable=False),
    Column("tenant_id", Text, nullable=False),
    Column("unit_id", Text, nullable=False),
    Column("table_id", Text, nullable=False),
    Column("opened_by", Text, nullable=False),
    Column("opened_at", TIMESTAMP(timezone=True), nullable=False),
    Column("closed_by", Text, nullable=True),
    Column("closed_at", TIMESTAMP(timezone=True), nullable=True),
    PrimaryKeyConstraint("id", name="pk_table_services"),
    # Âncora da FK composta dos pedidos.
    UniqueConstraint("tenant_id", "unit_id", "table_id", "id", name="uq_table_services_table_id"),
    ForeignKeyConstraint(
        ["tenant_id", "unit_id", "table_id"],
        ["dining_tables.tenant_id", "dining_tables.unit_id", "dining_tables.id"],
        name="fk_table_services_table",
        ondelete="RESTRICT",
    ),
    CheckConstraint(
        "(closed_by IS NULL) = (closed_at IS NULL)", name="ck_table_services_closed_together"
    ),
)

Index(
    UQ_TABLE_SERVICES_OPEN_TABLE,
    table_services.c.tenant_id,
    table_services.c.unit_id,
    table_services.c.table_id,
    unique=True,
    postgresql_where=text("closed_at IS NULL"),
)


orders = Table(
    "orders",
    ordering_metadata,
    Column("id", Text, nullable=False),
    Column("tenant_id", Text, nullable=False),
    Column("unit_id", Text, nullable=False),
    Column("service_id", Text, nullable=False),
    Column("table_id", Text, nullable=False),
    Column("author_kind", Text, nullable=False),
    Column("author_id", Text, nullable=True),
    Column("placed_at", TIMESTAMP(timezone=True), nullable=False),
    Column("status", Text, nullable=False),
    Column("status_changed_by", Text, nullable=True),
    Column("status_changed_at", TIMESTAMP(timezone=True), nullable=True),
    Column("version", Integer, nullable=False),
    # Nula no pedido do atendente, e nulo não conflita com nulo.
    Column("request_key", Text, nullable=True),
    PrimaryKeyConstraint("id", name="pk_orders"),
    UniqueConstraint("service_id", "request_key", name="uq_orders_service_request"),
    ForeignKeyConstraint(
        ["tenant_id", "unit_id", "table_id", "service_id"],
        [
            "table_services.tenant_id",
            "table_services.unit_id",
            "table_services.table_id",
            "table_services.id",
        ],
        name="fk_orders_service",
        ondelete="RESTRICT",
    ),
    CheckConstraint(f"author_kind IN ({_AUTHORS})", name="ck_orders_author_known"),
    CheckConstraint(
        "(author_kind = 'attendant') = (author_id IS NOT NULL)", name="ck_orders_author_has_account"
    ),
    CheckConstraint(f"status IN ({_STATUSES})", name="ck_orders_status_known"),
    CheckConstraint(
        "(status = 'received') = (version = 1) AND version >= 1", name="ck_orders_version"
    ),
    CheckConstraint(
        "(status = 'received') = (status_changed_by IS NULL) "
        "AND (status_changed_by IS NULL) = (status_changed_at IS NULL)",
        name="ck_orders_status_change",
    ),
)

Index(
    "ix_orders_pending",
    orders.c.tenant_id,
    orders.c.unit_id,
    orders.c.placed_at,
    postgresql_where=text(f"status IN ({_PENDING})"),
)
Index("ix_orders_service_id", orders.c.service_id)


order_items = Table(
    "order_items",
    ordering_metadata,
    Column("order_id", Text, nullable=False),
    Column("position", Integer, nullable=False),
    Column("product_id", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("unit_price", Numeric(7, 2), nullable=False),
    Column("quantity", Integer, nullable=False),
    Column("note", Text, nullable=True),
    PrimaryKeyConstraint("order_id", "position", name="pk_order_items"),
    ForeignKeyConstraint(
        ["order_id"], ["orders.id"], name="fk_order_items_order", ondelete="RESTRICT"
    ),
    CheckConstraint("position >= 1", name="ck_order_items_position_positive"),
    CheckConstraint("unit_price >= 0", name="ck_order_items_price_not_negative"),
    CheckConstraint("quantity >= 1", name="ck_order_items_quantity_positive"),
)
