"""Schemas do ponto de reposição e do aviso (Stage 9.7); quantidade viaja como texto."""

from pydantic import BaseModel, StrictBool

from restaurant_hub.features.inventory.adapters.inbound.http.schemas import StrictRequest
from restaurant_hub.features.inventory.application.dtos.replenishment import (
    ReorderPointResult,
    StockAlertResult,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure


class SetReorderPointRequest(StrictRequest):
    """O ponto novo, na unidade de medida do insumo; zero é "avise quando acabar"."""

    quantity: str


class SetStockAlertRequest(StrictRequest):
    """Ligar ou desligar o próprio aviso."""

    enabled: StrictBool


class ReorderPointResponse(BaseModel):
    """Um insumo com ponto: `reached` é no ponto ou abaixo dele; `shortfall`, quanto falta."""

    ingredient_id: str
    name: str
    measure: Measure
    reorder_point: str
    balance: str
    shortfall: str
    reached: bool

    @classmethod
    def from_result(cls, result: ReorderPointResult) -> "ReorderPointResponse":
        """Result → resposta."""
        return cls(
            ingredient_id=result.ingredient.ingredient_id,
            name=result.ingredient.name,
            measure=result.ingredient.measure,
            reorder_point=str(result.reorder_point),
            balance=str(result.balance),
            shortfall=str(result.shortfall),
            reached=result.reached,
        )


class StockAlertResponse(BaseModel):
    """O aviso da unidade para quem perguntou."""

    enabled: bool

    @classmethod
    def from_result(cls, result: StockAlertResult) -> "StockAlertResponse":
        """Result → resposta."""
        return cls(enabled=result.enabled)
