"""Schema PostgreSQL do BC pos, em SQLAlchemy Core — a fonte única dele.

As migrations `0016_pos_sales` e `0026_pos_connection` são o registro congelado. A venda, em duas
tabelas (ADR 10.1.0001):

1. **`sales_days`** — o dia gravado de uma unidade: de onde veio, quem enviou e quando. Existe
   mesmo sem produto, porque "não vendeu" é diferente de "ninguém importou".
2. **`sales_day_products`** — um produto vendido no dia, pelo código do PDV. A PK recusa o código
   repetido, e serve às leituras por dia e por intervalo. `CASCADE`: o produto só existe com o dia.

A ligação com o PDV, em outras duas (Stage 10.3):

3. **`pos_credentials`** — as chaves do restaurante, cifradas (`sealed`), com o id da chave do
   servidor que as abre (ADR 10.3.0001). Nenhuma coluna as tem em claro.
4. **`pos_shop_links`** — a loja de cada unidade. A PK garante uma loja por unidade; a `UNIQUE`, uma
   unidade por loja (ADR 10.3.0002).

Não há coluna para nada do cliente final. Dinheiro e quantidade são `NUMERIC`, exatos. Nenhuma FK
atravessa o bounded context (ADR 3.3.0002): `tenant_id`, `unit_id` e `imported_by` são texto
opaco, e o produto do `catalog` não aparece aqui.
"""

from sqlalchemy import (
    TIMESTAMP,
    CheckConstraint,
    Column,
    Date,
    ForeignKeyConstraint,
    MetaData,
    Numeric,
    PrimaryKeyConstraint,
    Table,
    Text,
    UniqueConstraint,
)

from restaurant_hub.features.pos.domain.entities.sales_day import SalesSource

# `MetaData` próprio do BC, somado aos outros em `migrations/env.py`.
pos_metadata = MetaData()

# Conjunto fechado derivado do domínio, nunca repetido à mão.
_SOURCES = ", ".join(f"'{source.value}'" for source in SalesSource)

sales_days = Table(
    "sales_days",
    pos_metadata,
    Column("tenant_id", Text, nullable=False),
    Column("unit_id", Text, nullable=False),
    Column("day", Date, nullable=False),
    Column("source", Text, nullable=False),
    Column("imported_by", Text, nullable=True),
    Column("imported_at", TIMESTAMP(timezone=True), nullable=False),
    PrimaryKeyConstraint("tenant_id", "unit_id", "day", name="pk_sales_days"),
    CheckConstraint(f"source IN ({_SOURCES})", name="ck_sales_days_source_known"),
    CheckConstraint(
        "source <> 'file' OR imported_by IS NOT NULL", name="ck_sales_days_file_has_author"
    ),
)

sales_day_products = Table(
    "sales_day_products",
    pos_metadata,
    Column("tenant_id", Text, nullable=False),
    Column("unit_id", Text, nullable=False),
    Column("day", Date, nullable=False),
    Column("product_code", Text, nullable=False),
    Column("product_name", Text, nullable=False),
    Column("quantity", Numeric(12, 3), nullable=False),
    Column("amount", Numeric(14, 2), nullable=False),
    PrimaryKeyConstraint(
        "tenant_id", "unit_id", "day", "product_code", name="pk_sales_day_products"
    ),
    ForeignKeyConstraint(
        ["tenant_id", "unit_id", "day"],
        ["sales_days.tenant_id", "sales_days.unit_id", "sales_days.day"],
        name="fk_sales_day_products_day",
        ondelete="CASCADE",
    ),
    CheckConstraint("quantity > 0", name="ck_sales_day_products_quantity_positive"),
    CheckConstraint("amount >= 0", name="ck_sales_day_products_amount_not_negative"),
)

pos_credentials = Table(
    "pos_credentials",
    pos_metadata,
    Column("tenant_id", Text, nullable=False),
    Column("key_id", Text, nullable=False),
    Column("sealed", Text, nullable=False),
    Column("saved_by", Text, nullable=False),
    Column("saved_at", TIMESTAMP(timezone=True), nullable=False),
    PrimaryKeyConstraint("tenant_id", name="pk_pos_credentials"),
)

pos_shop_links = Table(
    "pos_shop_links",
    pos_metadata,
    Column("tenant_id", Text, nullable=False),
    Column("unit_id", Text, nullable=False),
    Column("shop_id", Text, nullable=False),
    Column("shop_name", Text, nullable=False),
    Column("linked_by", Text, nullable=False),
    Column("linked_at", TIMESTAMP(timezone=True), nullable=False),
    PrimaryKeyConstraint("tenant_id", "unit_id", name="pk_pos_shop_links"),
    UniqueConstraint("tenant_id", "shop_id", name="uq_pos_shop_links_shop"),
)
