"""Tabelas do BC catalog, em SQLAlchemy Core.

As regras de `staff/adapters/out/postgres/tables.py`: `MetaData` próprio do BC, `Text` com o
limite no domínio, toda constraint nomeada, e `tenant_id` opaco, **sem FK** para identity (ADR
3.3.0002). Sem default de servidor: o repositório grava todas as colunas.
"""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    ForeignKeyConstraint,
    Integer,
    MetaData,
    Numeric,
    PrimaryKeyConstraint,
    Table,
    Text,
    UniqueConstraint,
)

metadata = MetaData()

products = Table(
    "products",
    metadata,
    Column("id", Text, nullable=False),
    Column("tenant_id", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("group_name", Text, nullable=True),
    Column("pos_code", Text, nullable=True),
    Column("active", Boolean, nullable=False),
    Column("version", Integer, nullable=False),
    PrimaryKeyConstraint("id", name="pk_products"),
    # L-PR3: `NULL` não colide com `NULL`, então produto sem código não conflita. Serve
    # também de índice das consultas por tenant.
    UniqueConstraint("tenant_id", "pos_code", name="uq_products_tenant_pos_code"),
    # Só para as FKs compostas do cardápio: a linha de um tenant não aponta para o produto de
    # outro.
    UniqueConstraint("tenant_id", "id", name="uq_products_tenant_id"),
    CheckConstraint("version >= 1", name="ck_products_version_positive"),
)

# Stage 11.3 (ADR 11.3.0001): no máximo uma linha por produto; sem linha, nunca foi editado.
menu_items = Table(
    "menu_items",
    metadata,
    Column("tenant_id", Text, nullable=False),
    Column("product_id", Text, nullable=False),
    Column("price", Numeric(10, 2), nullable=True),
    Column("description", Text, nullable=True),
    Column("position", Integer, nullable=False),
    Column("on_menu", Boolean, nullable=False),
    Column("version", Integer, nullable=False),
    PrimaryKeyConstraint("tenant_id", "product_id", name="pk_menu_items"),
    ForeignKeyConstraint(
        ["tenant_id", "product_id"],
        ["products.tenant_id", "products.id"],
        name="fk_menu_items_product",
        ondelete="RESTRICT",
    ),
    CheckConstraint("price >= 0", name="ck_menu_items_price_not_negative"),
    CheckConstraint("version >= 1", name="ck_menu_items_version_positive"),
)

# A linha existe enquanto o produto está esgotado na unidade.
sold_out_products = Table(
    "sold_out_products",
    metadata,
    Column("tenant_id", Text, nullable=False),
    Column("unit_id", Text, nullable=False),
    Column("product_id", Text, nullable=False),
    PrimaryKeyConstraint("tenant_id", "unit_id", "product_id", name="pk_sold_out_products"),
    ForeignKeyConstraint(
        ["tenant_id", "product_id"],
        ["products.tenant_id", "products.id"],
        name="fk_sold_out_products_product",
        ondelete="RESTRICT",
    ),
)
