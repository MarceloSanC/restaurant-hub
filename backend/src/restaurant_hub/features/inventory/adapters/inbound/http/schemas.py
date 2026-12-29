"""Schemas Pydantic de request e response, e o conversor de quantidade — BC inventory.

**Quantidade viaja como texto**, nos dois sentidos (`"12.500"`), como `weekly_hours` de staff
(ADR 3.6.0003): um número JSON passa por ponto flutuante em quase todo cliente. Número no
lugar do texto é 422.

Os requests recusam campo desconhecido: um `quantity` digitado errado numa contagem não pode
virar ausência silenciosa. Nenhum aceita restaurante, unidade ou autor.
"""

import re
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Final

from pydantic import BaseModel, ConfigDict, Field

from restaurant_hub.features.inventory.application.dtos.results import (
    IngredientResult,
    StockEntryResult,
    StockItemResult,
)
from restaurant_hub.features.inventory.domain.exceptions.errors import (
    InvalidConversionFactorError,
    InvalidQuantityError,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure

# O maior número de lançamento que a coluna `INTEGER` guarda; acima dele o driver levantaria
# `DataError`, que responderia 500.
MAX_ENTRY_NUMBER: Final = 2**31 - 1

EntryNumber = Annotated[int, Field(ge=1, le=MAX_ENTRY_NUMBER)]

# Só dígitos ASCII, ponto decimal e sinal. `Decimal()` aceitaria também `1_000`, `1e3`, `NaN`,
# espaço em volta e dígitos de outros alfabetos.
_DECIMAL_TEXT: Final = re.compile(r"-?[0-9]{1,20}(\.[0-9]{1,20})?")


def to_quantity(raw: str) -> Decimal:
    """Texto → `Decimal`; escala, sinal e teto são do domínio.

    Raises:
        InvalidQuantityError: não é um número decimal com ponto (422).
    """
    if _DECIMAL_TEXT.fullmatch(raw) is None:
        raise InvalidQuantityError("use só dígitos e ponto decimal, como 12.5")
    return Decimal(raw)


def to_factor(raw: str) -> Decimal:
    """Texto → `Decimal`, na mesma forma da quantidade.

    Raises:
        InvalidConversionFactorError: não é um número decimal com ponto (422).
    """
    if _DECIMAL_TEXT.fullmatch(raw) is None:
        raise InvalidConversionFactorError("use só dígitos e ponto decimal, como 12.5")
    return Decimal(raw)


class StrictRequest(BaseModel):
    """Corpo que recusa campo desconhecido."""

    model_config = ConfigDict(extra="forbid")


class CreateIngredientRequest(StrictRequest):
    """Cadastro de insumo; a unidade de medida não muda depois."""

    name: str
    measure: Measure


class RenameIngredientRequest(StrictRequest):
    """O nome novo do insumo."""

    name: str


class RecordMovementRequest(StrictRequest):
    """Entrada manual ou perda, conforme a rota."""

    quantity: str
    note: str | None = None


class RecordCountRequest(StrictRequest):
    """Contagem: o que há na prateleira."""

    counted_quantity: str
    note: str | None = None


class ReverseEntryRequest(StrictRequest):
    """Estorno do lançamento de número `entry_number`."""

    entry_number: EntryNumber
    note: str | None = None


class IngredientResponse(BaseModel):
    """O insumo cadastrado."""

    ingredient_id: str
    name: str
    measure: Measure

    @classmethod
    def from_result(cls, result: IngredientResult) -> "IngredientResponse":
        """Result → resposta."""
        return cls(ingredient_id=result.ingredient_id, name=result.name, measure=result.measure)


class StockItemResponse(BaseModel):
    """Um insumo e o saldo na unidade; `negative` avisa que falta algum lançamento."""

    ingredient_id: str
    name: str
    measure: Measure
    balance: str
    negative: bool

    @classmethod
    def from_result(cls, result: StockItemResult) -> "StockItemResponse":
        """Result → resposta."""
        return cls(
            ingredient_id=result.ingredient.ingredient_id,
            name=result.ingredient.name,
            measure=result.ingredient.measure,
            balance=str(result.balance),
            negative=result.negative,
        )


class StockEntryResponse(BaseModel):
    """Um lançamento; na contagem, `balance_after` é a quantidade contada."""

    number: int
    kind: str
    delta: str
    balance_after: str
    negative: bool
    recorded_by: str
    recorded_at: datetime
    note: str | None
    reverses: int | None
    invoice_id: str | None

    @classmethod
    def from_result(cls, result: StockEntryResult) -> "StockEntryResponse":
        """Result → resposta."""
        return cls(
            number=result.number,
            kind=result.kind,
            delta=str(result.delta),
            balance_after=str(result.balance_after),
            negative=result.negative,
            recorded_by=result.recorded_by,
            recorded_at=result.recorded_at,
            note=result.note,
            reverses=result.reverses,
            invoice_id=result.invoice_id,
        )
