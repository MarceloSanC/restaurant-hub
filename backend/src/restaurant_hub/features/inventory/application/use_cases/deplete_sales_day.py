"""Use case: baixar do estoque a venda de um dia, ou refazer a baixa (Stage 9.6)."""

from restaurant_hub.features.inventory.application.dtos.sales_depletion import (
    DepleteSalesDayCommand,
    SalesDepletionResult,
)
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STOCK,
    AccessGuard,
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
from restaurant_hub.features.inventory.application.ports.out.sales_depletion_repository import (
    SalesDepletionRepository,
)
from restaurant_hub.features.inventory.application.ports.out.sales_read_port import SalesReadPort
from restaurant_hub.features.inventory.application.ports.out.unit_timezone_reader import (
    UnitTimezoneReader,
)
from restaurant_hub.features.inventory.application.use_cases._sales_day import SalesDaySources
from restaurant_hub.features.inventory.domain.entities.sales_depletion import SalesDayAddress
from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryStamp
from restaurant_hub.shared.application.ports.out.clock import Clock


class DepleteSalesDayUseCase:
    """Leva o livro ao que a venda do dia consumiu, pelas fichas de agora.

    Repetir não soma: refazer compara com o que o dia já baixou e só lança a mudança. O insumo
    contado depois do dia não é tocado (ADR 9.6.0001 §3).
    """

    def __init__(  # noqa: PLR0913 — seis ports de saída, o relógio e o guard
        self,
        sales: SalesReadPort,
        products: ProductReadPort,
        recipes: RecipeRepository,
        ingredients: IngredientRepository,
        timezones: UnitTimezoneReader,
        depletions: SalesDepletionRepository,
        clock: Clock,
        guard: AccessGuard,
    ) -> None:
        self._sources = SalesDaySources(sales, products, recipes, ingredients, timezones)
        self._depletions = depletions
        self._clock = clock
        self._guard = guard

    def execute(self, command: DepleteSalesDayCommand) -> SalesDepletionResult:
        """Baixa e devolve o dia como ficou, com o que foi vendido e não baixou.

        Raises:
            SalesDayNotImportedError: ninguém importou a venda do dia.
            UnitTimezoneUnavailableError: a unidade não tem fuso utilizável.
            IngredientNotFoundError: um insumo foi apagado durante a baixa.
            InvalidQuantityError: o consumo de um insumo passa do máximo de um lançamento.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        scope = self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_STOCK,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        address = SalesDayAddress(command.tenant_id, command.unit_id, command.day)
        now = self._clock.now()
        reading = self._sources.read(address, now)
        stamp = EntryStamp(scope.user_id, now)
        depleted = self._depletions.replace_day(
            address,
            reading.ingredient_ids,
            lambda depletion, ledgers: reading.consumption.deplete(depletion, ledgers, stamp),
        )
        return reading.to_result(depleted.depletion, depleted.ingredients)
