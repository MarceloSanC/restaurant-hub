"""Command, query e result da baixa pela venda do dia (Stage 9.6)."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from restaurant_hub.features.inventory.application.dtos.results import IngredientResult
from restaurant_hub.features.inventory.application.ports.out.access_guard import Actor
from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId, UnitId


@dataclass(frozen=True)
class DepleteSalesDayCommand:
    """Baixar, ou refazer, o dia de venda da unidade."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    day: date


@dataclass(frozen=True)
class GetSalesDepletionQuery:
    """O que o dia baixou e o que refazê-lo mudaria, sem gravar nada."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    day: date


class NotDepletedReason(StrEnum):
    """Por que um item vendido não baixou nada."""

    NO_PRODUCT = "no_product"
    NO_RECIPE = "no_recipe"


@dataclass(frozen=True)
class NotDepletedResult:
    """Um item vendido que não baixou nada.

    Attributes:
        product_id: o produto sem ficha; `None` quando nenhum produto tem o código.
    """

    product_code: str
    product_name: str
    quantity: Decimal
    reason: NotDepletedReason
    product_id: str | None


@dataclass(frozen=True)
class IngredientDepletionResult:
    """Um insumo do dia, na escala da medida dele.

    Attributes:
        consumed: o que a venda gasta pelas fichas de agora.
        depleted: o que está baixado no livro por este dia.
        counted: o insumo foi contado depois do dia, e a baixa dele não muda mais.
        negative: o saldo está negativo (ADR 9.2.0001 §4).
    """

    ingredient: IngredientResult
    consumed: Decimal
    depleted: Decimal
    counted: bool
    balance: Decimal
    negative: bool


@dataclass(frozen=True)
class SalesDepletionResult:
    """A baixa de um dia.

    Attributes:
        sales_imported_at: quando a venda usada na conta foi importada.
        recipes_as_of: o instante das fichas usadas na conta: são as de agora, e não as do dia.
        depleted_by: quem fez a última mudança; `None` se o dia nunca foi baixado.
        depleted_at: quando foi.
        up_to_date: baixar o dia agora não mudaria nada.
        ingredients: por insumo, na ordem do cadastro.
        not_depleted: o que foi vendido e não baixou, por código.
        depleted_by_name: o nome de quem fez a última mudança, só na consulta (ADR 0.0.0039); `None`
            sem nome.
    """

    day: date
    sales_imported_at: datetime
    recipes_as_of: datetime
    depleted_by: str | None
    depleted_at: datetime | None
    up_to_date: bool
    ingredients: tuple[IngredientDepletionResult, ...]
    not_depleted: tuple[NotDepletedResult, ...]
    depleted_by_name: str | None = None
