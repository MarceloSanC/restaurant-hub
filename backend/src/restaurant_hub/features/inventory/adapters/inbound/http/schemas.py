"""Schemas Pydantic de request e response, e o conversor de quantidade — BC inventory.

**Quantidade viaja como texto**, nos dois sentidos (`"12.500"`), como `weekly_hours` de staff
(ADR 3.6.0003): um número JSON passa por ponto flutuante em quase todo cliente. Número no
lugar do texto é 422.

Os requests recusam campo desconhecido: um `quantity` digitado errado numa contagem não pode
virar ausência silenciosa. Nenhum aceita restaurante, unidade ou autor.
"""

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictInt

from restaurant_hub.features.inventory.application.dtos.results import (
    IngredientResult,
    ProductWithoutRecipeResult,
    RecipeResult,
    StockEntryResult,
    StockItemResult,
)
from restaurant_hub.features.inventory.domain.exceptions.errors import (
    InvalidConversionFactorError,
    InvalidQuantityError,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure
from restaurant_hub.shared.application.input_limits import MAX_ID_LENGTH, MAX_LIST_ITEMS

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
    """Entrada manual ou perda, conforme a rota.

    `request_id` é um UUID sorteado por quem envia, para este envio: repeti-lo com o mesmo valor
    devolve o lançamento já gravado. Sem ele, cada envio lança.
    """

    quantity: str
    note: str | None = None
    request_id: UUID | None = None

    @property
    def request_key(self) -> str | None:
        """A chave do envio, na forma em que se grava."""
        return None if self.request_id is None else str(self.request_id)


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
    sales_day: date | None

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
            sales_day=result.sales_day,
        )


class ListedStockEntryResponse(StockEntryResponse):
    """Um lançamento do histórico; `recorded_by_name` é nulo quando a conta não tem nome."""

    recorded_by_name: str | None = None

    @classmethod
    def from_result(cls, result: StockEntryResult) -> "ListedStockEntryResponse":
        """Result → resposta."""
        entry = StockEntryResponse.from_result(result)
        return cls(**entry.model_dump(), recorded_by_name=result.recorded_by_name)


# ---------------------------------------------------------------------------
# Ficha técnica (Stage 9.5)
# ---------------------------------------------------------------------------


class RecipeItemRequest(StrictRequest):
    """Um insumo da ficha; `quantity` é por porção vendida, na unidade de medida do insumo."""

    ingredient_id: Annotated[str, Field(max_length=MAX_ID_LENGTH)]
    quantity: str


class SaveRecipeRequest(StrictRequest):
    """A ficha inteira sobre a versão vista; `expected_version` zero é "não havia ficha"."""

    items: Annotated[list[RecipeItemRequest], Field(max_length=MAX_LIST_ITEMS)]
    # O teto deixa a versão seguinte caber na coluna `INTEGER`.
    expected_version: StrictInt = Field(ge=0, lt=2**31 - 1)


class RecipeItemResponse(BaseModel):
    """Um insumo da ficha."""

    ingredient_id: str
    name: str
    measure: Measure
    quantity: str


class RecipeResponse(BaseModel):
    """A ficha do produto; `version` volta na gravação como `expected_version`."""

    product_id: str
    version: int
    items: list[RecipeItemResponse]

    @classmethod
    def from_result(cls, result: RecipeResult) -> "RecipeResponse":
        """Result → resposta."""
        return cls(
            product_id=result.product_id,
            version=result.version,
            items=[
                RecipeItemResponse(
                    ingredient_id=item.ingredient.ingredient_id,
                    name=item.ingredient.name,
                    measure=item.ingredient.measure,
                    quantity=str(item.quantity),
                )
                for item in result.items
            ],
        )


class ProductWithoutRecipeResponse(BaseModel):
    """Um produto ativo sem ficha."""

    product_id: str
    name: str

    @classmethod
    def from_result(cls, result: ProductWithoutRecipeResult) -> "ProductWithoutRecipeResponse":
        """Result → resposta."""
        return cls(product_id=result.product_id, name=result.name)
