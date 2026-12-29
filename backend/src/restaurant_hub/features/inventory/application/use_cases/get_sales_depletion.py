"""Use case: consultar a baixa de um dia de venda (Stage 9.6)."""

from dataclasses import replace

from restaurant_hub.features.inventory.application.dtos.sales_depletion import (
    GetSalesDepletionQuery,
    SalesDepletionResult,
)
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STOCK,
    AccessGuard,
)
from restaurant_hub.features.inventory.application.ports.out.author_names import AuthorNames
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
from restaurant_hub.shared.application.ports.out.clock import Clock


class GetSalesDepletionUseCase:
    """O que o dia baixou, ao lado do que ele baixaria agora; não grava nada."""

    def __init__(  # noqa: PLR0913 — sete ports de saída, o relógio e o guard
        self,
        sales: SalesReadPort,
        products: ProductReadPort,
        recipes: RecipeRepository,
        ingredients: IngredientRepository,
        timezones: UnitTimezoneReader,
        depletions: SalesDepletionRepository,
        authors: AuthorNames,
        clock: Clock,
        guard: AccessGuard,
    ) -> None:
        self._sources = SalesDaySources(sales, products, recipes, ingredients, timezones)
        self._depletions = depletions
        self._authors = authors
        self._clock = clock
        self._guard = guard

    def execute(self, query: GetSalesDepletionQuery) -> SalesDepletionResult:
        """A baixa do dia; antes da primeira, é a prévia dela.

        Raises:
            SalesDayNotImportedError: ninguém importou a venda do dia.
            UnitTimezoneUnavailableError: a unidade não tem fuso utilizável.
            IngredientNotFoundError: um insumo foi apagado durante a leitura.
            InvalidQuantityError: o consumo de um insumo passa do máximo de um lançamento.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            query.actor,
            PERMISSION_MANAGE_STOCK,
            tenant_id=query.tenant_id,
            unit_id=query.unit_id,
        )
        address = SalesDayAddress(query.tenant_id, query.unit_id, query.day)
        reading = self._sources.read(address, self._clock.now())
        depletion, ledgers = self._depletions.find_day(address, reading.ingredient_ids)
        result = reading.to_result(depletion, reading.consumption.compare(depletion, ledgers))
        if result.depleted_by is None:
            return result
        # O nome de quem baixou, lido agora (ADR 0.0.0039 §5).
        names = self._authors.names_of(query.tenant_id, frozenset({result.depleted_by}))
        return replace(result, depleted_by_name=names.get(result.depleted_by))
