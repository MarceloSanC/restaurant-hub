"""Results do BC inventory — o que sai da camada application, sem entidade de domínio.

Quantidade e saldo saem escritos na escala da unidade de medida do insumo.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from restaurant_hub.features.inventory.application.ports.out.product_read_port import ProductRecord
from restaurant_hub.features.inventory.domain.entities.ingredient import Ingredient
from restaurant_hub.features.inventory.domain.entities.recipe import Recipe
from restaurant_hub.features.inventory.domain.entities.stock_entry import StockEntry
from restaurant_hub.features.inventory.domain.value_objects.identifiers import ProductId
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure


@dataclass(frozen=True)
class IngredientResult:
    """O insumo cadastrado."""

    ingredient_id: str
    name: str
    measure: Measure


@dataclass(frozen=True)
class StockItemResult:
    """Um insumo do restaurante e o saldo dele na unidade.

    Attributes:
        balance: o saldo; zero quando nunca houve lançamento.
        negative: o aviso de que falta algum lançamento (ADR 9.2.0001 §4).
    """

    ingredient: IngredientResult
    balance: Decimal
    negative: bool


@dataclass(frozen=True)
class StockEntryResult:
    """Um lançamento do histórico.

    Attributes:
        number: a posição no livro do insumo na unidade.
        kind: `receipt`, `loss`, `count`, `reversal`, `invoice` ou `sale`.
        delta: a variação, com sinal.
        balance_after: o saldo depois dele; na contagem, a quantidade contada.
        negative: o saldo ficou negativo (ADR 9.2.0001 §4).
        recorded_by: a conta que lançou.
        recorded_at: quando.
        note: a observação, se houve.
        reverses: no estorno, o número do lançamento desfeito.
        invoice_id: na entrada por nota, a nota recebida.
        sales_day: na baixa pela venda, o dia vendido.
        recorded_by_name: o nome de quem lançou, só no histórico (ADR 0.0.0039); `None` sem nome.
    """

    number: int
    kind: str
    delta: Decimal
    balance_after: Decimal
    negative: bool
    recorded_by: str
    recorded_at: datetime
    note: str | None
    reverses: int | None
    invoice_id: str | None
    sales_day: date | None
    recorded_by_name: str | None = None


def to_ingredient_result(ingredient: Ingredient) -> IngredientResult:
    """`Ingredient` → result."""
    return IngredientResult(
        ingredient_id=ingredient.id, name=ingredient.name, measure=ingredient.measure
    )


def to_stock_item_result(ingredient: Ingredient, balance: Decimal) -> StockItemResult:
    """O insumo e o saldo → result."""
    return StockItemResult(
        ingredient=to_ingredient_result(ingredient),
        balance=ingredient.measure.at_scale(balance),
        negative=balance < 0,
    )


def to_stock_entry_result(entry: StockEntry, measure: Measure) -> StockEntryResult:
    """`StockEntry` → result, na escala do insumo."""
    return StockEntryResult(
        number=entry.number,
        kind=entry.kind.value,
        delta=measure.at_scale(entry.delta),
        balance_after=measure.at_scale(entry.balance_after),
        negative=entry.balance_after < 0,
        recorded_by=entry.stamp.recorded_by,
        recorded_at=entry.stamp.recorded_at,
        note=entry.stamp.note,
        reverses=entry.reverses,
        invoice_id=None if entry.invoice is None else entry.invoice.invoice_id,
        sales_day=None if entry.sales is None else entry.sales.day,
    )


# Stage 9.5 — ficha técnica.


@dataclass(frozen=True)
class RecipeItemResult:
    """Um insumo da ficha e a quantidade por porção, na escala da unidade de medida."""

    ingredient: IngredientResult
    quantity: Decimal


@dataclass(frozen=True)
class RecipeResult:
    """A ficha técnica de um produto.

    Attributes:
        items: os insumos, na ordem do cadastro.
        version: a versão gravada, ou zero se nunca houve ficha.
    """

    product_id: str
    items: tuple[RecipeItemResult, ...]
    version: int


@dataclass(frozen=True)
class ProductWithoutRecipeResult:
    """Um produto ativo cuja venda ainda não sabe o que consumir."""

    product_id: str
    name: str


def to_recipe_result(
    product_id: ProductId, recipe: Recipe | None, ingredients: Iterable[Ingredient]
) -> RecipeResult:
    """A ficha, ou a ausência dela, com os insumos do cadastro → result."""
    quantities = {item.ingredient_id: item.quantity for item in recipe.items} if recipe else {}
    return RecipeResult(
        product_id=product_id,
        items=tuple(
            RecipeItemResult(to_ingredient_result(ingredient), quantities[ingredient.id].amount)
            for ingredient in ingredients
            if ingredient.id in quantities
        ),
        version=recipe.version if recipe else 0,
    )


def to_product_without_recipe_result(product: ProductRecord) -> ProductWithoutRecipeResult:
    """O produto pendente → result."""
    return ProductWithoutRecipeResult(product_id=product.product_id, name=product.name)
