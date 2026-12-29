"""Schemas Pydantic de resposta — BC pos.

**Dinheiro e quantidade viajam como texto** (`"1234.50"`), como em staff e inventory (ADR
3.6.0003): um número JSON passa por ponto flutuante em quase todo cliente.

Não há schema de request: o corpo do envio é o próprio arquivo (ADR 10.1.0002 §1).
"""

from datetime import date, datetime
from typing import Annotated, Final

from fastapi import Path, Query
from pydantic import BaseModel

from restaurant_hub.features.pos.application.dtos.results import (
    ImportedDayResult,
    ImportSalesFileResult,
    SalesDayResult,
    SalesDayTotalResult,
    SalesMonthResult,
    SoldProductResult,
)

# Texto, e não `date`: o Pydantic aceitaria também um número, lido como segundos desde 1970. O ano
# começa em 1 porque o ano zero não existe em `date`.
_YEAR: Final = "[1-9][0-9]{3}"
_MONTH: Final = "(0[1-9]|1[0-2])"

MonthText = Annotated[str, Query(pattern=f"^{_YEAR}-{_MONTH}$", examples=["2026-12"])]
DayPath = Annotated[date, Path(examples=["2026-12-28"])]


def to_month(raw: str) -> date:
    """`2026-12` → o dia 1 do mês."""
    return date.fromisoformat(f"{raw}-01")


class ImportedDayResponse(BaseModel):
    """Um dia gravado; `replaced` diz que a venda anterior dele foi substituída."""

    day: date
    replaced: bool
    product_count: int
    amount: str

    @classmethod
    def from_result(cls, result: ImportedDayResult) -> "ImportedDayResponse":
        """Result → resposta."""
        return cls(
            day=result.day,
            replaced=result.replaced,
            product_count=result.product_count,
            amount=str(result.amount),
        )


class ImportSalesFileResponse(BaseModel):
    """Os dias que o arquivo gravou, em ordem."""

    days: list[ImportedDayResponse]

    @classmethod
    def from_result(cls, result: ImportSalesFileResult) -> "ImportSalesFileResponse":
        """Result → resposta."""
        return cls(days=[ImportedDayResponse.from_result(day) for day in result.days])


class SoldProductResponse(BaseModel):
    """Um produto vendido; `amount` é o total cobrado, não o preço unitário."""

    product_code: str
    product_name: str
    quantity: str
    amount: str

    @classmethod
    def from_result(cls, result: SoldProductResult) -> "SoldProductResponse":
        """Result → resposta."""
        return cls(
            product_code=result.product_code,
            product_name=result.product_name,
            quantity=str(result.quantity),
            amount=str(result.amount),
        )


class SalesDayResponse(BaseModel):
    """A venda do dia, em ordem de código do produto."""

    day: date
    source: str
    imported_by: str | None
    imported_at: datetime
    amount: str
    products: list[SoldProductResponse]

    @classmethod
    def from_result(cls, result: SalesDayResult) -> "SalesDayResponse":
        """Result → resposta."""
        return cls(
            day=result.day,
            source=result.source,
            imported_by=result.imported_by,
            imported_at=result.imported_at,
            amount=str(result.amount),
            products=[SoldProductResponse.from_result(product) for product in result.products],
        )


class SalesDayTotalResponse(BaseModel):
    """O total de um dia importado."""

    day: date
    source: str
    imported_at: datetime
    product_count: int
    amount: str

    @classmethod
    def from_result(cls, result: SalesDayTotalResult) -> "SalesDayTotalResponse":
        """Result → resposta."""
        return cls(
            day=result.day,
            source=result.source,
            imported_at=result.imported_at,
            product_count=result.product_count,
            amount=str(result.amount),
        )


class SalesMonthResponse(BaseModel):
    """Os totais do mês; o dia que não está em `days` não foi importado."""

    month: str
    amount: str
    days: list[SalesDayTotalResponse]

    @classmethod
    def from_result(cls, result: SalesMonthResult) -> "SalesMonthResponse":
        """Result → resposta."""
        return cls(
            month=result.first_day.isoformat()[:7],
            amount=str(result.amount),
            days=[SalesDayTotalResponse.from_result(day) for day in result.days],
        )
