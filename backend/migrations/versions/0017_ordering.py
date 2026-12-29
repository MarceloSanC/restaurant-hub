"""ordering — mesas, atendimentos, pedidos e itens (Stage 11.2, ADR 11.2.0001).

Cria `dining_tables`, `table_services`, `orders` e `order_items`, o schema de
`features/ordering/adapters/out/postgres/tables.py`. Escrita à mão, com os conjuntos fechados
congelados aqui: a migration descreve o schema do dia em que foi aplicada.

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "dining_tables",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("unit_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_dining_tables"),
        sa.UniqueConstraint("tenant_id", "unit_id", "id", name="uq_dining_tables_unit_id"),
        sa.UniqueConstraint("tenant_id", "unit_id", "name", name="uq_dining_tables_unit_name"),
        sa.UniqueConstraint("code", name="uq_dining_tables_code"),
    )
    op.create_table(
        "table_services",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("unit_id", sa.Text(), nullable=False),
        sa.Column("table_id", sa.Text(), nullable=False),
        sa.Column("opened_by", sa.Text(), nullable=False),
        sa.Column("opened_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("closed_by", sa.Text(), nullable=True),
        sa.Column("closed_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_table_services"),
        sa.UniqueConstraint(
            "tenant_id", "unit_id", "table_id", "id", name="uq_table_services_table_id"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "unit_id", "table_id"],
            ["dining_tables.tenant_id", "dining_tables.unit_id", "dining_tables.id"],
            name="fk_table_services_table",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "(closed_by IS NULL) = (closed_at IS NULL)", name="ck_table_services_closed_together"
        ),
    )
    op.create_index(
        "uq_table_services_open_table",
        "table_services",
        ["tenant_id", "unit_id", "table_id"],
        unique=True,
        postgresql_where=sa.text("closed_at IS NULL"),
    )
    op.create_table(
        "orders",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("unit_id", sa.Text(), nullable=False),
        sa.Column("service_id", sa.Text(), nullable=False),
        sa.Column("table_id", sa.Text(), nullable=False),
        sa.Column("author_kind", sa.Text(), nullable=False),
        sa.Column("author_id", sa.Text(), nullable=True),
        sa.Column("placed_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("status_changed_by", sa.Text(), nullable=True),
        sa.Column("status_changed_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_orders"),
        sa.ForeignKeyConstraint(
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
        sa.CheckConstraint("author_kind IN ('attendant', 'table')", name="ck_orders_author_known"),
        sa.CheckConstraint(
            "(author_kind = 'attendant') = (author_id IS NOT NULL)",
            name="ck_orders_author_has_account",
        ),
        sa.CheckConstraint(
            "status IN ('received', 'preparing', 'ready', 'delivered', 'cancelled')",
            name="ck_orders_status_known",
        ),
        sa.CheckConstraint(
            "(status = 'received') = (version = 1) AND version >= 1", name="ck_orders_version"
        ),
        sa.CheckConstraint(
            "(status = 'received') = (status_changed_by IS NULL) "
            "AND (status_changed_by IS NULL) = (status_changed_at IS NULL)",
            name="ck_orders_status_change",
        ),
    )
    op.create_index(
        "ix_orders_pending",
        "orders",
        ["tenant_id", "unit_id", "placed_at"],
        postgresql_where=sa.text("status IN ('received', 'preparing', 'ready')"),
    )
    op.create_index("ix_orders_service_id", "orders", ["service_id"])
    op.create_table(
        "order_items",
        sa.Column("order_id", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("unit_price", sa.Numeric(7, 2), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("order_id", "position", name="pk_order_items"),
        sa.ForeignKeyConstraint(
            ["order_id"], ["orders.id"], name="fk_order_items_order", ondelete="RESTRICT"
        ),
        sa.CheckConstraint("position >= 1", name="ck_order_items_position_positive"),
        sa.CheckConstraint("unit_price >= 0", name="ck_order_items_price_not_negative"),
        sa.CheckConstraint("quantity >= 1", name="ck_order_items_quantity_positive"),
    )


def downgrade() -> None:
    op.drop_table("order_items")
    op.drop_table("orders")
    op.drop_table("table_services")
    op.drop_table("dining_tables")
