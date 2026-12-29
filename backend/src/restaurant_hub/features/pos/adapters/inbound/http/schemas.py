"""Schemas Pydantic — BC pos.

**Dinheiro e quantidade viajam como texto** (`"1234.50"`), como em staff e inventory (ADR
3.6.0003): um número JSON passa por ponto flutuante em quase todo cliente.

O corpo do envio não tem schema: é o próprio arquivo (ADR 10.1.0002 §1). **As chaves do PDV só
existem no request**, como `SecretStr`; nenhuma resposta tem campo para elas (ADR 10.3.0001 §5).
"""

import re
from datetime import date, datetime
from typing import Annotated, Final

from fastapi import Path, Query
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, SecretStr

from restaurant_hub.features.pos.application.dtos.results import (
    ImportedDayResult,
    ImportSalesFileResult,
    PosConnectionResult,
    PosShopResult,
    SalesDayResult,
    SalesDayTotalResult,
    SalesMonthResult,
    ShopLinkResult,
    SoldProductResult,
    SyncSalesResult,
)

# Texto, e não `date`: o Pydantic aceitaria também um número, lido como segundos desde 1970. O ano
# começa em 1 porque o ano zero não existe em `date`.
_YEAR: Final = "[1-9][0-9]{3}"
_MONTH: Final = "(0[1-9]|1[0-2])"

_ISO_DAY: Final = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

MonthText = Annotated[str, Query(pattern=f"^{_YEAR}-{_MONTH}$", examples=["2026-12"])]
DayPath = Annotated[date, Path(examples=["2026-12-28"])]


def _iso_text(value: object) -> object:
    """Só texto `AAAA-MM-DD`: o Pydantic leria um número como segundos desde 1970."""
    if not isinstance(value, str) or not _ISO_DAY.fullmatch(value):
        raise ValueError("a data precisa estar na forma AAAA-MM-DD")
    return value


IsoDay = Annotated[date, BeforeValidator(_iso_text), Field(examples=["2026-12-28"])]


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
    """A venda do dia, em ordem de código do produto.

    `imported_by_name` é nulo quando ninguém pediu a importação ou a conta não tem nome.
    """

    day: date
    source: str
    imported_by: str | None
    imported_by_name: str | None = None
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
            imported_by_name=result.imported_by_name,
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


class SavePosCredentialsRequest(BaseModel):
    """As chaves que o suporte do PDV entregou ao restaurante."""

    model_config = ConfigDict(extra="forbid")

    access_key: SecretStr
    secret_key: SecretStr


class LinkUnitShopRequest(BaseModel):
    """A loja do PDV que é esta unidade."""

    model_config = ConfigDict(extra="forbid")

    shop_id: str = Field(min_length=1, max_length=200)


class SyncSalesRequest(BaseModel):
    """O período a buscar no PDV, com os dois dias incluídos; até 7 dias."""

    model_config = ConfigDict(extra="forbid")

    first_day: IsoDay
    last_day: IsoDay


class ShopLinkResponse(BaseModel):
    """A loja do PDV de uma unidade; `shop_name` é o nome que ela tinha ao ser ligada."""

    unit_id: str
    shop_id: str
    shop_name: str
    linked_at: datetime

    @classmethod
    def from_result(cls, result: ShopLinkResult) -> "ShopLinkResponse":
        """Result → resposta."""
        return cls(
            unit_id=result.unit_id,
            shop_id=result.shop_id,
            shop_name=result.shop_name,
            linked_at=result.linked_at,
        )


class PosConnectionResponse(BaseModel):
    """Se há chaves gravadas e desde quando; a chave nunca volta."""

    connected: bool
    saved_at: datetime | None
    links: list[ShopLinkResponse]

    @classmethod
    def from_result(cls, result: PosConnectionResult) -> "PosConnectionResponse":
        """Result → resposta."""
        return cls(
            connected=result.saved_at is not None,
            saved_at=result.saved_at,
            links=[ShopLinkResponse.from_result(link) for link in result.links],
        )


class PosShopResponse(BaseModel):
    """Uma loja da conta do PDV."""

    shop_id: str
    name: str
    active: bool


class PosShopsResponse(BaseModel):
    """As lojas da conta, na ordem do PDV."""

    shops: list[PosShopResponse]

    @classmethod
    def from_result(cls, result: tuple[PosShopResult, ...]) -> "PosShopsResponse":
        """Result → resposta."""
        return cls(
            shops=[
                PosShopResponse(shop_id=shop.shop_id, name=shop.name, active=shop.active)
                for shop in result
            ]
        )


class SyncSalesResponse(BaseModel):
    """O que a sincronização gravou.

    `kept_days` são os dias sem venda no PDV em que ficou a venda enviada por arquivo. As devoluções
    (`refund_count`) não são descontadas. `unmatched_sale_count` conta as vendas em que a soma dos
    itens difere do total cobrado.
    """

    days: list[ImportedDayResponse]
    kept_days: list[date]
    refund_count: int
    unmatched_sale_count: int

    @classmethod
    def from_result(cls, result: SyncSalesResult) -> "SyncSalesResponse":
        """Result → resposta."""
        return cls(
            days=[ImportedDayResponse.from_result(day) for day in result.days],
            kept_days=list(result.kept_days),
            refund_count=result.refund_count,
            unmatched_sale_count=result.unmatched_sale_count,
        )
