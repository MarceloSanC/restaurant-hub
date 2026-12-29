"""Commands do BC inventory. Todos levam o ator: o use case autoriza de novo."""

from dataclasses import dataclass
from decimal import Decimal

from restaurant_hub.features.inventory.application.ports.out.access_guard import Actor
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    ProductId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure


@dataclass(frozen=True)
class CreateIngredientCommand:
    """Cadastrar um insumo do restaurante, a partir de uma unidade em que o ator atua."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    name: str
    measure: Measure


@dataclass(frozen=True)
class RenameIngredientCommand:
    """Trocar o nome de um insumo, que vale para todas as unidades."""

    actor: Actor
    tenant_id: TenantId
    ingredient_id: IngredientId
    name: str


@dataclass(frozen=True)
class DeleteIngredientCommand:
    """Apagar um insumo sem lançamentos."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    ingredient_id: IngredientId


@dataclass(frozen=True)
class RecordReceiptCommand:
    """Entrada manual de `quantity` do insumo na unidade.

    `request_key` é a chave que o cliente deu ao envio e repete se precisar reenviá-lo.
    """

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    ingredient_id: IngredientId
    quantity: Decimal
    note: str | None = None
    request_key: str | None = None


@dataclass(frozen=True)
class RecordLossCommand:
    """Perda de `quantity` do insumo na unidade.

    `request_key` é a chave que o cliente deu ao envio e repete se precisar reenviá-lo.
    """

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    ingredient_id: IngredientId
    quantity: Decimal
    note: str | None = None
    request_key: str | None = None


@dataclass(frozen=True)
class RecordCountCommand:
    """Contagem: `counted_quantity` é o que há na prateleira."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    ingredient_id: IngredientId
    counted_quantity: Decimal
    note: str | None = None


@dataclass(frozen=True)
class ReverseEntryCommand:
    """Estornar o lançamento `entry_number` do insumo na unidade."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    ingredient_id: IngredientId
    entry_number: int
    note: str | None = None


# Stage 9.5 — ficha técnica.


@dataclass(frozen=True)
class RecipeItemInput:
    """Um insumo da ficha a gravar e a quantidade por porção vendida."""

    ingredient_id: IngredientId
    quantity: Decimal


@dataclass(frozen=True)
class SaveRecipeCommand:
    """Substituir a ficha técnica inteira do produto.

    Attributes:
        items: a ficha nova; vazia, o produto volta a ficar sem ficha.
        expected_version: a versão que o editor viu; zero se não havia ficha.
    """

    actor: Actor
    tenant_id: TenantId
    product_id: ProductId
    items: tuple[RecipeItemInput, ...]
    expected_version: int
