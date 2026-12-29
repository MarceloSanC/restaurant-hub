"""Schemas da baixa pela venda do dia — BC inventory (Stage 9.6).

Não há schema de request: o dia vem no path, e a venda e as fichas já estão no servidor.
Quantidade viaja como texto (`schemas.py`).
"""

from datetime import date, datetime
from typing import Annotated

from fastapi import Path
from pydantic import BaseModel

from restaurant_hub.features.inventory.application.dtos.sales_depletion import (
    IngredientDepletionResult,
    NotDepletedReason,
    NotDepletedResult,
    SalesDepletionResult,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure

SalesDayPath = Annotated[date, Path(examples=["2026-12-28"])]


class IngredientDepletionResponse(BaseModel):
    """Um insumo do dia.

    `consumed` é o que a venda gasta pelas fichas usadas; `depleted`, o que está baixado. Os dois só
    diferem quando falta refazer o dia, ou quando `counted` diz que uma contagem posterior já
    acertou o saldo e a baixa deste insumo não muda mais.
    """

    ingredient_id: str
    name: str
    measure: Measure
    consumed: str
    depleted: str
    counted: bool
    balance: str
    negative: bool

    @classmethod
    def from_result(cls, result: IngredientDepletionResult) -> "IngredientDepletionResponse":
        """Result → resposta."""
        return cls(
            ingredient_id=result.ingredient.ingredient_id,
            name=result.ingredient.name,
            measure=result.ingredient.measure,
            consumed=str(result.consumed),
            depleted=str(result.depleted),
            counted=result.counted,
            balance=str(result.balance),
            negative=result.negative,
        )


class NotDepletedResponse(BaseModel):
    """Um item vendido que não baixou nada, e por quê."""

    product_code: str
    product_name: str
    quantity: str
    reason: NotDepletedReason
    product_id: str | None

    @classmethod
    def from_result(cls, result: NotDepletedResult) -> "NotDepletedResponse":
        """Result → resposta."""
        return cls(
            product_code=result.product_code,
            product_name=result.product_name,
            quantity=str(result.quantity),
            reason=result.reason,
            product_id=result.product_id,
        )


class SalesDepletionResponse(BaseModel):
    """A baixa do dia.

    `recipes_as_of` é o instante das fichas técnicas usadas em `consumed`: são as de agora, e não
    as do dia da venda. `up_to_date` falso é o dia a baixar, ou a refazer porque a venda ou uma
    ficha mudou.
    """

    day: date
    sales_imported_at: datetime
    recipes_as_of: datetime
    depleted_by: str | None
    depleted_at: datetime | None
    up_to_date: bool
    ingredients: list[IngredientDepletionResponse]
    not_depleted: list[NotDepletedResponse]

    @classmethod
    def from_result(cls, result: SalesDepletionResult) -> "SalesDepletionResponse":
        """Result → resposta."""
        return cls(
            day=result.day,
            sales_imported_at=result.sales_imported_at,
            recipes_as_of=result.recipes_as_of,
            depleted_by=result.depleted_by,
            depleted_at=result.depleted_at,
            up_to_date=result.up_to_date,
            ingredients=[IngredientDepletionResponse.from_result(i) for i in result.ingredients],
            not_depleted=[NotDepletedResponse.from_result(item) for item in result.not_depleted],
        )


class ConsultedSalesDepletionResponse(SalesDepletionResponse):
    """A baixa consultada; o nome é nulo sem baixa, ou quando a conta não tem nome."""

    depleted_by_name: str | None = None

    @classmethod
    def from_result(cls, result: SalesDepletionResult) -> "ConsultedSalesDepletionResponse":
        """Result → resposta."""
        depletion = SalesDepletionResponse.from_result(result)
        return cls(**depletion.model_dump(), depleted_by_name=result.depleted_by_name)
