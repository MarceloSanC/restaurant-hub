"""Tabela do BC catalog, em SQLAlchemy Core.

As regras de `staff/adapters/out/postgres/tables.py`: `MetaData` próprio do BC, `Text` com o
limite no domínio, toda constraint nomeada, e `tenant_id` opaco, **sem FK** para identity (ADR
3.3.0002). Sem default de servidor: o repositório grava todas as colunas.
"""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Integer,
    MetaData,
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
    CheckConstraint("version >= 1", name="ck_products_version_positive"),
)
