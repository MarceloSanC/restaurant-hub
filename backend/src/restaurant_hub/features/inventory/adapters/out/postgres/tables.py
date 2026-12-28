"""Schema PostgreSQL do BC inventory, em SQLAlchemy Core — a fonte única dele.

A migration `0014_inventory` é o registro congelado. Duas tabelas:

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

Quantidade é `NUMERIC(20, 3)`: exata, com as três casas da unidade de medida mais fina.
Nenhuma FK atravessa o bounded context (ADR 3.3.0002): `tenant_id`, `unit_id` e `recorded_by`
são texto opaco.
"""

from sqlalchemy import (
    TIMESTAMP,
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
    CheckConstraint(f"kind IN ({_KINDS})", name="ck_stock_entries_kind_known"),
    CheckConstraint("number >= 1", name="ck_stock_entries_number_positive"),
    CheckConstraint("number > 1 OR balance_after = delta", name="ck_stock_entries_first_from_zero"),
    CheckConstraint(
        "(kind = 'reversal') = (reverses IS NOT NULL)",
        name="ck_stock_entries_reverses_iff_reversal",
    ),
    CheckConstraint(
        "CASE kind WHEN 'receipt' THEN delta > 0 WHEN 'loss' THEN delta < 0 "
        "WHEN 'count' THEN balance_after >= 0 ELSE delta <> 0 END",
        name="ck_stock_entries_delta_matches_kind",
    ),
)
