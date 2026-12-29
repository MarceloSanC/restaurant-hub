"""Schema PostgreSQL do BC inventory, em SQLAlchemy Core — a fonte única dele.

As migrations `0014_inventory`, `0015_invoices`, `0022_recipes`, `0027_sales_depletions`,
`0035_stock_entry_request_key` e `0038_not_stock_items` são o registro congelado. As tabelas:

1. **`ingredients`** — o cadastro do restaurante. `uq_ingredients_tenant_id` não é redundante
   com a PK: é a âncora da FK composta dos lançamentos.
2. **`stock_entries`** — o livro, só de acréscimo (nenhum método do adapter altera ou apaga).
   - A PK `(tenant_id, unit_id, ingredient_id, number)` é também o índice do saldo: ler o
     último lançamento é uma busca nele, de trás para frente (ADR 9.2.0001 §1).
   - A FK do insumo leva o `tenant_id` (ADR 3.3.0001): lançamento de um restaurante sobre
     insumo de outro é irrepresentável. É `RESTRICT`: insumo com histórico não se apaga.
   - A FK do estorno aponta para o mesmo livro, e `uq_stock_entries_reverses` garante um
     estorno só por lançamento.
   - As `CHECK` repetem o que uma linha sozinha permite conferir. Que a corrente de saldos
     fecha de uma linha para a outra é garantia do lock e do domínio, com teste.
3. **`recipes`** e **`recipe_items`** — a ficha técnica do produto e os insumos dela (Stage 9.5).
   - A ficha se endereça pelo produto; `version` é a da última gravação.
   - A FK do insumo é `RESTRICT`: insumo em ficha não se apaga. O índice sobre ela serve à
     remoção de insumo e à lista dos produtos que o usam.
4. **`invoices`** — as notas de compra recebidas (ADR 9.4.0001). O índice único parcial
   `uq_invoices_active_access_key` é o que impede a mesma nota de entrar duas vezes no
   restaurante, inclusive em envios simultâneos; estornada, ela sai do índice.
5. **`supplier_item_links`** — item de fornecedor → insumo e fator, por unidade (ADR 9.4.0002).
   A FK do insumo é `CASCADE`: apagado o insumo sem lançamentos, a ligação some com ele.
   A linha sem insumo e sem fator é a marca "não é estoque" (ADR 9.4.0003). Como a PK dá uma linha
   só por item, ele nunca está ligado e marcado ao mesmo tempo.
   - **`invoice_not_stock_items`** — os itens marcados de cada nota recebida, como ela os escreveu.
     Quantidade e valor são `NUMERIC` sem escala, que devolve as casas que recebeu.
6. **`sales_depletions`** — os dias de venda já baixados, um por unidade e dia (ADR 9.6.0001). O
   lançamento de venda aponta o dia e a revisão dele, e `uq_stock_entries_sales_day` é o que
   impede a mesma revisão de baixar duas vezes o mesmo insumo.

6. **`reorder_points`** — o ponto de reposição do insumo na unidade (Stage 9.7). A FK do insumo é
   `CASCADE`, como a da ligação: é configuração, não histórico.
7. **`stock_alert_subscriptions`** — as contas que ligaram o aviso na unidade (Stage 9.7).

O lançamento de nota aponta a nota e o item dela, na mesma unidade: a FK leva `unit_id`.

Quantidade é `NUMERIC(20, 3)`: exata, com as três casas da unidade de medida mais fina.
Nenhuma FK atravessa o bounded context (ADR 3.3.0002): `tenant_id`, `unit_id`, `product_id` e
`recorded_by` são texto opaco.
"""

from sqlalchemy import (
    TIMESTAMP,
    CheckConstraint,
    Column,
    Date,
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

from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryKind
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure

# `MetaData` próprio do BC, somado aos outros em `migrations/env.py`.
inventory_metadata = MetaData()

_QUANTITY = Numeric(20, 3)


def _in_list(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


# Conjuntos fechados derivados do domínio, nunca repetidos à mão.
_MEASURES = _in_list(tuple(measure.value for measure in Measure))
_KINDS = _in_list(tuple(kind.value for kind in EntryKind))

# Nomes que o tradutor de integridade e os testes citam.
UQ_INGREDIENTS_TENANT_NAME = "uq_ingredients_tenant_name"
FK_STOCK_ENTRIES_INGREDIENT = "fk_stock_entries_ingredient"
UQ_INVOICES_ACTIVE_ACCESS_KEY = "uq_invoices_active_access_key"
FK_SUPPLIER_ITEM_LINKS_INGREDIENT = "fk_supplier_item_links_ingredient"
FK_RECIPE_ITEMS_INGREDIENT = "fk_recipe_items_ingredient"
FK_REORDER_POINTS_INGREDIENT = "fk_reorder_points_ingredient"


ingredients = Table(
    "ingredients",
    inventory_metadata,
    Column("id", Text, nullable=False),
    Column("tenant_id", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("measure", Text, nullable=False),
    PrimaryKeyConstraint("id", name="pk_ingredients"),
    UniqueConstraint("tenant_id", "id", name="uq_ingredients_tenant_id"),
    UniqueConstraint("tenant_id", "name", name=UQ_INGREDIENTS_TENANT_NAME),
    CheckConstraint(f"measure IN ({_MEASURES})", name="ck_ingredients_measure_known"),
)


stock_entries = Table(
    "stock_entries",
    inventory_metadata,
    Column("tenant_id", Text, nullable=False),
    Column("unit_id", Text, nullable=False),
    Column("ingredient_id", Text, nullable=False),
    Column("number", Integer, nullable=False),
    Column("kind", Text, nullable=False),
    Column("delta", _QUANTITY, nullable=False),
    Column("balance_after", _QUANTITY, nullable=False),
    Column("recorded_by", Text, nullable=False),
    Column("recorded_at", TIMESTAMP(timezone=True), nullable=False),
    Column("note", Text, nullable=True),
    Column("reverses", Integer, nullable=True),
    Column("invoice_id", Text, nullable=True),
    Column("invoice_item", Integer, nullable=True),
    Column("sales_day", Date, nullable=True),
    Column("sales_revision", Integer, nullable=True),
    Column("request_key", Text, nullable=True),
    PrimaryKeyConstraint(
        "tenant_id", "unit_id", "ingredient_id", "number", name="pk_stock_entries"
    ),
    ForeignKeyConstraint(
        ["tenant_id", "ingredient_id"],
        ["ingredients.tenant_id", "ingredients.id"],
        name=FK_STOCK_ENTRIES_INGREDIENT,
        ondelete="RESTRICT",
    ),
    ForeignKeyConstraint(
        ["tenant_id", "unit_id", "ingredient_id", "reverses"],
        [
            "stock_entries.tenant_id",
            "stock_entries.unit_id",
            "stock_entries.ingredient_id",
            "stock_entries.number",
        ],
        name="fk_stock_entries_reverses",
        ondelete="RESTRICT",
    ),
    UniqueConstraint(
        "tenant_id", "unit_id", "ingredient_id", "reverses", name="uq_stock_entries_reverses"
    ),
    ForeignKeyConstraint(
        ["tenant_id", "unit_id", "invoice_id"],
        ["invoices.tenant_id", "invoices.unit_id", "invoices.id"],
        name="fk_stock_entries_invoice",
        ondelete="RESTRICT",
    ),
    CheckConstraint(f"kind IN ({_KINDS})", name="ck_stock_entries_kind_known"),
    CheckConstraint("number >= 1", name="ck_stock_entries_number_positive"),
    CheckConstraint("number > 1 OR balance_after = delta", name="ck_stock_entries_first_from_zero"),
    CheckConstraint(
        "(kind = 'reversal') = (reverses IS NOT NULL)",
        name="ck_stock_entries_reverses_iff_reversal",
    ),
    CheckConstraint(
        "CASE kind WHEN 'receipt' THEN delta > 0 WHEN 'invoice' THEN delta > 0 "
        "WHEN 'loss' THEN delta < 0 WHEN 'sale' THEN delta < 0 "
        "WHEN 'count' THEN balance_after >= 0 ELSE delta <> 0 END",
        name="ck_stock_entries_delta_matches_kind",
    ),
    CheckConstraint(
        "(kind = 'invoice') = (invoice_id IS NOT NULL) "
        "AND (invoice_id IS NULL) = (invoice_item IS NULL)",
        name="ck_stock_entries_invoice_iff_kind",
    ),
    # Um lançamento por item; é também por onde o estorno acha os lançamentos da nota.
    Index(
        "uq_stock_entries_invoice_item",
        "invoice_id",
        "invoice_item",
        unique=True,
        postgresql_where=text("invoice_id IS NOT NULL"),
    ),
    # Stage 9.6 — baixa pela venda do dia (ADR 9.6.0001).
    ForeignKeyConstraint(
        ["tenant_id", "unit_id", "sales_day"],
        ["sales_depletions.tenant_id", "sales_depletions.unit_id", "sales_depletions.day"],
        name="fk_stock_entries_sales_day",
        ondelete="RESTRICT",
    ),
    CheckConstraint(
        "(kind = 'sale') = (sales_day IS NOT NULL) "
        "AND (sales_day IS NULL) = (sales_revision IS NULL)",
        name="ck_stock_entries_sales_day_iff_kind",
    ),
    # É também por onde refazer o dia acha o que ele já baixou.
    Index(
        "uq_stock_entries_sales_day",
        "tenant_id",
        "unit_id",
        "sales_day",
        "ingredient_id",
        "sales_revision",
        unique=True,
        postgresql_where=text("sales_day IS NOT NULL"),
    ),
    # A última contagem de um insumo, sem percorrer o livro dele.
    Index(
        "ix_stock_entries_counts",
        "tenant_id",
        "unit_id",
        "ingredient_id",
        "recorded_at",
        postgresql_where=text("kind = 'count'"),
    ),
    # Issue #426 — o envio repetido não vira outro lançamento; é também por onde ele se acha.
    Index(
        "uq_stock_entries_request",
        "tenant_id",
        "unit_id",
        "ingredient_id",
        "request_key",
        unique=True,
        postgresql_where=text("request_key IS NOT NULL"),
    ),
)


invoices = Table(
    "invoices",
    inventory_metadata,
    Column("id", Text, nullable=False),
    Column("tenant_id", Text, nullable=False),
    Column("unit_id", Text, nullable=False),
    Column("access_key", Text, nullable=False),
    Column("supplier_tax_id", Text, nullable=False),
    Column("supplier_name", Text, nullable=False),
    Column("issued_at", TIMESTAMP(timezone=True), nullable=False),
    Column("received_by", Text, nullable=False),
    Column("received_at", TIMESTAMP(timezone=True), nullable=False),
    Column("reversed_by", Text, nullable=True),
    Column("reversed_at", TIMESTAMP(timezone=True), nullable=True),
    PrimaryKeyConstraint("id", name="pk_invoices"),
    # Âncora da FK composta dos lançamentos.
    UniqueConstraint("tenant_id", "unit_id", "id", name="uq_invoices_unit_id"),
    CheckConstraint(
        "(reversed_by IS NULL) = (reversed_at IS NULL)", name="ck_invoices_reversal_complete"
    ),
    Index(
        UQ_INVOICES_ACTIVE_ACCESS_KEY,
        "tenant_id",
        "access_key",
        unique=True,
        postgresql_where=text("reversed_at IS NULL"),
    ),
    # A lista da unidade, da mais recente para a mais antiga.
    Index("ix_invoices_unit_received", "tenant_id", "unit_id", "received_at", "id"),
)


supplier_item_links = Table(
    "supplier_item_links",
    inventory_metadata,
    Column("tenant_id", Text, nullable=False),
    Column("unit_id", Text, nullable=False),
    Column("supplier_tax_id", Text, nullable=False),
    Column("item_code", Text, nullable=False),
    Column("item_unit", Text, nullable=False),
    Column("ingredient_id", Text, nullable=True),
    Column("factor", Numeric(12, 6), nullable=True),
    PrimaryKeyConstraint(
        "tenant_id",
        "unit_id",
        "supplier_tax_id",
        "item_code",
        "item_unit",
        name="pk_supplier_item_links",
    ),
    ForeignKeyConstraint(
        ["tenant_id", "ingredient_id"],
        ["ingredients.tenant_id", "ingredients.id"],
        name=FK_SUPPLIER_ITEM_LINKS_INGREDIENT,
        ondelete="CASCADE",
    ),
    CheckConstraint("factor > 0", name="ck_supplier_item_links_factor_positive"),
    # Os dois são a ligação; nenhum é a marca "não é estoque" (ADR 9.4.0003).
    CheckConstraint(
        "(ingredient_id IS NULL) = (factor IS NULL)", name="ck_supplier_item_links_linked_or_marked"
    ),
)


# Issue #445 — os itens da nota que não são estoque (ADR 9.4.0003).
invoice_not_stock_items = Table(
    "invoice_not_stock_items",
    inventory_metadata,
    Column("tenant_id", Text, nullable=False),
    Column("unit_id", Text, nullable=False),
    Column("invoice_id", Text, nullable=False),
    Column("item_number", Integer, nullable=False),
    Column("item_code", Text, nullable=False),
    Column("item_unit", Text, nullable=False),
    Column("description", Text, nullable=False),
    Column("sold_quantity", Numeric, nullable=False),
    Column("total", Numeric, nullable=False),
    PrimaryKeyConstraint("invoice_id", "item_number", name="pk_invoice_not_stock_items"),
    ForeignKeyConstraint(
        ["tenant_id", "unit_id", "invoice_id"],
        ["invoices.tenant_id", "invoices.unit_id", "invoices.id"],
        name="fk_invoice_not_stock_items_invoice",
        ondelete="RESTRICT",
    ),
    CheckConstraint("sold_quantity > 0", name="ck_invoice_not_stock_items_quantity_positive"),
)


# Stage 9.5 — ficha técnica (ADR 9.5.0001).
recipes = Table(
    "recipes",
    inventory_metadata,
    Column("tenant_id", Text, nullable=False),
    Column("product_id", Text, nullable=False),
    Column("version", Integer, nullable=False),
    PrimaryKeyConstraint("tenant_id", "product_id", name="pk_recipes"),
    CheckConstraint("version >= 1", name="ck_recipes_version_positive"),
)


recipe_items = Table(
    "recipe_items",
    inventory_metadata,
    Column("tenant_id", Text, nullable=False),
    Column("product_id", Text, nullable=False),
    Column("ingredient_id", Text, nullable=False),
    Column("quantity", _QUANTITY, nullable=False),
    PrimaryKeyConstraint("tenant_id", "product_id", "ingredient_id", name="pk_recipe_items"),
    ForeignKeyConstraint(
        ["tenant_id", "product_id"],
        ["recipes.tenant_id", "recipes.product_id"],
        name="fk_recipe_items_recipe",
        ondelete="CASCADE",
    ),
    ForeignKeyConstraint(
        ["tenant_id", "ingredient_id"],
        ["ingredients.tenant_id", "ingredients.id"],
        name=FK_RECIPE_ITEMS_INGREDIENT,
        ondelete="RESTRICT",
    ),
    CheckConstraint("quantity > 0", name="ck_recipe_items_quantity_positive"),
    Index("ix_recipe_items_ingredient", "tenant_id", "ingredient_id"),
)


# Stage 9.6 — baixa pela venda do dia (ADR 9.6.0001).
sales_depletions = Table(
    "sales_depletions",
    inventory_metadata,
    Column("tenant_id", Text, nullable=False),
    Column("unit_id", Text, nullable=False),
    Column("day", Date, nullable=False),
    Column("revision", Integer, nullable=False),
    Column("first_depleted_at", TIMESTAMP(timezone=True), nullable=False),
    Column("depleted_by", Text, nullable=False),
    Column("depleted_at", TIMESTAMP(timezone=True), nullable=False),
    PrimaryKeyConstraint("tenant_id", "unit_id", "day", name="pk_sales_depletions"),
    CheckConstraint("revision >= 1", name="ck_sales_depletions_revision_positive"),
)


# Stage 9.7 — ponto de reposição e aviso (ADR 9.7.0001).
reorder_points = Table(
    "reorder_points",
    inventory_metadata,
    Column("tenant_id", Text, nullable=False),
    Column("unit_id", Text, nullable=False),
    Column("ingredient_id", Text, nullable=False),
    Column("quantity", _QUANTITY, nullable=False),
    PrimaryKeyConstraint("tenant_id", "unit_id", "ingredient_id", name="pk_reorder_points"),
    ForeignKeyConstraint(
        ["tenant_id", "ingredient_id"],
        ["ingredients.tenant_id", "ingredients.id"],
        name=FK_REORDER_POINTS_INGREDIENT,
        ondelete="CASCADE",
    ),
    CheckConstraint("quantity >= 0", name="ck_reorder_points_quantity_not_negative"),
)


stock_alert_subscriptions = Table(
    "stock_alert_subscriptions",
    inventory_metadata,
    Column("tenant_id", Text, nullable=False),
    Column("unit_id", Text, nullable=False),
    Column("user_id", Text, nullable=False),
    PrimaryKeyConstraint("tenant_id", "unit_id", "user_id", name="pk_stock_alert_subscriptions"),
)
