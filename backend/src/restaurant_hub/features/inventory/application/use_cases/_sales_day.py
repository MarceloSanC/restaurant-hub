"""O que um dia de venda consumiu: a conta que baixar e consultar o dia fazem igual.

A venda vem de pos, por código do PDV; o código vira produto em catalog; o produto vira insumos
pela ficha técnica. O que não chega ao fim do caminho é pendência, e não derruba o dia (ADR
0.0.0034 §2). Tudo é lido **agora**: não há histórico de ficha nem de código.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from restaurant_hub.features.inventory.application.dtos.results import to_ingredient_result
from restaurant_hub.features.inventory.application.dtos.sales_depletion import (
    IngredientDepletionResult,
    NotDepletedReason,
    NotDepletedResult,
    SalesDepletionResult,
)
from restaurant_hub.features.inventory.application.errors import (
    IngredientNotFoundError,
    SalesDayNotImportedError,
)
from restaurant_hub.features.inventory.application.ports.out.ingredient_repository import (
    IngredientRepository,
)
from restaurant_hub.features.inventory.application.ports.out.product_read_port import (
    ProductReadPort,
)
from restaurant_hub.features.inventory.application.ports.out.recipe_repository import (
    RecipeRepository,
)
from restaurant_hub.features.inventory.application.ports.out.sales_read_port import SalesReadPort
from restaurant_hub.features.inventory.application.ports.out.unit_timezone_reader import (
    UnitTimezoneReader,
)
from restaurant_hub.features.inventory.domain.entities.ingredient import Ingredient
from restaurant_hub.features.inventory.domain.entities.sales_depletion import (
    IngredientDepletion,
    SalesDayAddress,
    SalesDayConsumption,
    SalesDepletion,
)
from restaurant_hub.features.inventory.domain.exceptions.errors import InvalidQuantityError
from restaurant_hub.features.inventory.domain.services.consumption import consumption_of
from restaurant_hub.features.inventory.domain.services.sales_day_end import sales_day_end
from restaurant_hub.features.inventory.domain.value_objects.identifiers import IngredientId
from restaurant_hub.features.inventory.domain.value_objects.measure import MAX_QUANTITY, Quantity


@dataclass(frozen=True)
class SalesDayReading:
    """O consumo do dia e o que a resposta precisa dizer dele."""

    consumption: SalesDayConsumption
    imported_at: datetime
    read_at: datetime
    not_depleted: tuple[NotDepletedResult, ...]
    ingredients: tuple[Ingredient, ...]

    @property
    def ingredient_ids(self) -> frozenset[IngredientId]:
        """Os insumos que o dia consumiu."""
        return frozenset(self.consumption.quantities)

    def to_result(
        self, depletion: SalesDepletion | None, lines: tuple[IngredientDepletion, ...]
    ) -> SalesDepletionResult:
        """O dia como ficou → result."""
        by_id = {line.ingredient_id: line for line in lines}
        return SalesDepletionResult(
            day=self.consumption.address.day,
            sales_imported_at=self.imported_at,
            recipes_as_of=self.read_at,
            depleted_by=None if depletion is None else depletion.stamp.recorded_by,
            depleted_at=None if depletion is None else depletion.stamp.recorded_at,
            up_to_date=depletion is not None and not any(line.pending for line in lines),
            ingredients=tuple(
                _to_ingredient_depletion_result(ingredient, by_id[ingredient.id])
                for ingredient in self.ingredients
                if ingredient.id in by_id
            ),
            not_depleted=self.not_depleted,
        )


@dataclass(frozen=True)
class SalesDaySources:
    """Os ports de onde sai o consumo de um dia."""

    sales: SalesReadPort
    products: ProductReadPort
    recipes: RecipeRepository
    ingredients: IngredientRepository
    timezones: UnitTimezoneReader

    def read(self, address: SalesDayAddress, now: datetime) -> SalesDayReading:
        """O consumo do dia pelas fichas de agora.

        Raises:
            SalesDayNotImportedError: ninguém importou a venda do dia.
            UnitTimezoneUnavailableError: a unidade não tem fuso utilizável.
            IngredientNotFoundError: um insumo da ficha foi apagado durante a leitura.
            InvalidQuantityError: o consumo de um insumo passa do máximo de um lançamento.
        """
        tenant_id = address.tenant_id
        sales = self.sales.find_sales_day(tenant_id, address.unit_id, address.day)
        if sales is None:
            raise SalesDayNotImportedError(address.day)
        products = self.products.find_by_pos_codes(
            tenant_id, frozenset(item.product_code for item in sales.products)
        )
        consumption = consumption_of(
            # Um produto tem um código só, e a venda traz um item por código: não há o que somar.
            {
                products[item.product_code].product_id: item.quantity
                for item in sales.products
                if item.product_code in products
            },
            self.recipes.list_by_products(
                tenant_id, frozenset(product.product_id for product in products.values())
            ),
        )
        not_depleted = []
        for item in sales.products:
            product = products.get(item.product_code)
            if product is None or product.product_id in consumption.without_recipe:
                not_depleted.append(
                    NotDepletedResult(
                        product_code=item.product_code,
                        product_name=item.product_name,
                        quantity=item.quantity,
                        reason=NotDepletedReason.NO_PRODUCT
                        if product is None
                        else NotDepletedReason.NO_RECIPE,
                        product_id=None if product is None else product.product_id,
                    )
                )
        ingredients = self.ingredients.list_all(tenant_id)
        return SalesDayReading(
            consumption=SalesDayConsumption(
                address=address,
                ends_at=sales_day_end(
                    address.day, self.timezones.timezone_of(tenant_id, address.unit_id)
                ),
                quantities=_quantities(consumption.by_ingredient.items(), ingredients),
            ),
            imported_at=sales.imported_at,
            read_at=now,
            not_depleted=tuple(not_depleted),
            ingredients=ingredients,
        )


def _quantities(
    totals: Iterable[tuple[IngredientId, Decimal]], ingredients: tuple[Ingredient, ...]
) -> dict[IngredientId, Quantity]:
    """Os totais do dia na escala de cada medida: o único arredondamento da conta.

    O total que some na escala (0,3 g de um insumo em g) não vira lançamento.
    """
    known = {ingredient.id: ingredient for ingredient in ingredients}
    quantities = {}
    for ingredient_id, total in totals:
        ingredient = known.get(ingredient_id)
        if ingredient is None:
            raise IngredientNotFoundError(ingredient_id)
        if total > MAX_QUANTITY:
            raise InvalidQuantityError(
                f"a venda do dia gastaria {total} de {ingredient.name!r}, acima do máximo de "
                f"{MAX_QUANTITY}; confira a ficha técnica e a venda"
            )
        amount = ingredient.measure.at_scale(total)
        if amount:
            quantities[ingredient_id] = Quantity(amount, ingredient.measure)
    return quantities


def _to_ingredient_depletion_result(
    ingredient: Ingredient, line: IngredientDepletion
) -> IngredientDepletionResult:
    at_scale = ingredient.measure.at_scale
    return IngredientDepletionResult(
        ingredient=to_ingredient_result(ingredient),
        consumed=at_scale(line.consumed),
        depleted=at_scale(line.depleted),
        counted=line.counted,
        balance=at_scale(line.balance),
        negative=line.balance < 0,
    )
