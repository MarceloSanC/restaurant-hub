"""Schemas Pydantic do BC catalog. Pydantic vive só aqui (LAYOUT §7).

Nenhum request tem o restaurante: ele vem do token (ADR 0.0.0005). Os limites de texto são do
domínio, que responde com a regra violada; aqui só se confere a forma.

**Preço viaja como texto**, nos dois sentidos (`"12.50"`), como a quantidade do estoque: um
número JSON passa por ponto flutuante em quase todo cliente. Número no lugar do texto é 422.
"""

import re
from decimal import Decimal
from typing import Final

from pydantic import BaseModel, Field, StrictBool, StrictInt

from restaurant_hub.features.catalog.application.dtos.results import (
    MenuGroupResult,
    MenuItemPageResult,
    MenuItemResult,
    OfferedProductResult,
    PosImportItemResult,
    PosImportResult,
    PosImportSkipReason,
    PosImportStatus,
    ProductPageResult,
    ProductResult,
    SkippedPosProductResult,
    UnitMenuResult,
)
from restaurant_hub.features.catalog.application.use_cases.import_pos_products import (
    MAX_IMPORT_ITEMS,
)
from restaurant_hub.features.catalog.domain.exceptions.errors import InvalidPriceError
from restaurant_hub.shared.application.input_limits import MAX_ID_LENGTH

# Só dígitos ASCII, ponto decimal e sinal. `Decimal()` aceitaria também `1_000`, `1e3`, `NaN`,
# espaço em volta e dígitos de outros alfabetos.
_DECIMAL_TEXT: Final = re.compile(r"-?[0-9]{1,20}(\.[0-9]{1,20})?")


def to_price_amount(raw: str | None) -> Decimal | None:
    """Texto → `Decimal`; sinal, casas e teto são do domínio.

    Raises:
        InvalidPriceError: não é um número decimal com ponto (422).
    """
    if raw is None:
        return None
    if _DECIMAL_TEXT.fullmatch(raw) is None:
        raise InvalidPriceError("aceita só dígitos e ponto decimal, como 12.50")
    return Decimal(raw)


class CreateProductRequest(BaseModel):
    """`POST /products` — o produto nasce ativo."""

    name: str
    group: str | None = None
    pos_code: str | None = None


class UpdateProductRequest(BaseModel):
    """`PUT /products/{product_id}` — o cadastro inteiro sobre a versão vista.

    Todo campo é obrigatório: um `group` esquecido viraria "sem grupo" sem aviso.
    """

    name: str
    group: str | None
    pos_code: str | None
    active: StrictBool
    expected_version: StrictInt = Field(ge=1)


class ProductResponse(BaseModel):
    """O cadastro de um produto; `version` volta na edição como `expected_version`."""

    id: str
    name: str
    group: str | None
    pos_code: str | None
    active: bool
    version: int

    @classmethod
    def from_result(cls, result: ProductResult) -> "ProductResponse":
        """Do result da application."""
        return cls(
            id=result.id,
            name=result.name,
            group=result.group,
            pos_code=result.pos_code,
            active=result.active,
            version=result.version,
        )


class ProductPageResponse(BaseModel):
    """Uma página de produtos."""

    products: list[ProductResponse]
    has_more: bool

    @classmethod
    def from_result(cls, result: ProductPageResult) -> "ProductPageResponse":
        """Do result da application."""
        return cls(
            products=[ProductResponse.from_result(product) for product in result.products],
            has_more=result.has_more,
        )


class PosImportItemResponse(BaseModel):
    """Um produto do PDV e o que o cadastro tem dele."""

    pos_code: str
    name: str
    active: bool
    status: PosImportStatus
    problem: str | None
    product: ProductResponse | None
    same_name: list[ProductResponse]

    @classmethod
    def from_result(cls, result: PosImportItemResult) -> "PosImportItemResponse":
        """Do result da application."""
        return cls(
            pos_code=result.pos_code,
            name=result.name,
            active=result.active,
            status=result.status,
            problem=result.problem,
            product=ProductResponse.from_result(result.product) if result.product else None,
            same_name=[ProductResponse.from_result(product) for product in result.same_name],
        )


class PosImportPreviewResponse(BaseModel):
    """`GET /products/pos-import` — todos os produtos do PDV, sem página."""

    items: list[PosImportItemResponse]

    @classmethod
    def from_result(cls, result: tuple[PosImportItemResult, ...]) -> "PosImportPreviewResponse":
        """Do result da application."""
        return cls(items=[PosImportItemResponse.from_result(item) for item in result])


class NewPosProductRequest(BaseModel):
    """Um produto do PDV a cadastrar, com o nome e o grupo conferidos."""

    pos_code: str
    name: str
    group: str | None = None


class PosProductLinkRequest(BaseModel):
    """O código do PDV de um produto já cadastrado sem código."""

    pos_code: str
    product_id: str = Field(max_length=MAX_ID_LENGTH)


class ImportPosProductsRequest(BaseModel):
    """`POST /products/pos-import` — o que a pessoa confirmou da prévia."""

    create: list[NewPosProductRequest] = Field(default=[], max_length=MAX_IMPORT_ITEMS)
    link: list[PosProductLinkRequest] = Field(default=[], max_length=MAX_IMPORT_ITEMS)


class SkippedPosProductResponse(BaseModel):
    """Um item que não foi gravado e o motivo."""

    pos_code: str
    reason: PosImportSkipReason
    product: ProductResponse | None

    @classmethod
    def from_result(cls, result: SkippedPosProductResult) -> "SkippedPosProductResponse":
        """Do result da application."""
        return cls(
            pos_code=result.pos_code,
            reason=result.reason,
            product=ProductResponse.from_result(result.product) if result.product else None,
        )


class PosImportResponse(BaseModel):
    """O que a confirmação fez."""

    created: list[ProductResponse]
    linked: list[ProductResponse]
    skipped: list[SkippedPosProductResponse]

    @classmethod
    def from_result(cls, result: PosImportResult) -> "PosImportResponse":
        """Do result da application."""
        return cls(
            created=[ProductResponse.from_result(product) for product in result.created],
            linked=[ProductResponse.from_result(product) for product in result.linked],
            skipped=[SkippedPosProductResponse.from_result(item) for item in result.skipped],
        )


class EditMenuItemRequest(BaseModel):
    """`PUT /menu/items/{product_id}` — os dados de cardápio inteiros sobre a versão vista.

    `expected_version` é 0 para o produto cujo cardápio ninguém gravou ainda.
    """

    price: str | None
    description: str | None
    position: StrictInt
    on_menu: StrictBool
    expected_version: StrictInt = Field(ge=0)


class SetSoldOutRequest(BaseModel):
    """`PUT /units/{unit_id}/menu/{product_id}/sold-out` — o estado pedido."""

    sold_out: StrictBool


class MenuItemResponse(BaseModel):
    """Os dados de cardápio de um produto, para quem edita."""

    product_id: str
    name: str
    group: str | None
    active: bool
    price: str | None
    description: str | None
    position: int
    on_menu: bool
    version: int

    @classmethod
    def from_result(cls, result: MenuItemResult) -> "MenuItemResponse":
        """Do result da application."""
        return cls(
            product_id=result.product_id,
            name=result.name,
            group=result.group,
            active=result.active,
            price=str(result.price) if result.price is not None else None,
            description=result.description,
            position=result.position,
            on_menu=result.on_menu,
            version=result.version,
        )


class MenuItemPageResponse(BaseModel):
    """Uma página de dados de cardápio."""

    items: list[MenuItemResponse]
    has_more: bool

    @classmethod
    def from_result(cls, result: MenuItemPageResult) -> "MenuItemPageResponse":
        """Do result da application."""
        return cls(
            items=[MenuItemResponse.from_result(item) for item in result.items],
            has_more=result.has_more,
        )


class OfferedProductResponse(BaseModel):
    """Um produto no cardápio da unidade."""

    product_id: str
    name: str
    description: str | None
    price: str
    sold_out: bool

    @classmethod
    def from_result(cls, result: OfferedProductResult) -> "OfferedProductResponse":
        """Do result da application."""
        return cls(
            product_id=result.product_id,
            name=result.name,
            description=result.description,
            price=str(result.price),
            sold_out=result.sold_out,
        )


class MenuGroupResponse(BaseModel):
    """Um grupo do cardápio; `name` nulo reúne os produtos sem grupo."""

    name: str | None
    products: list[OfferedProductResponse]

    @classmethod
    def from_result(cls, result: MenuGroupResult) -> "MenuGroupResponse":
        """Do result da application."""
        return cls(
            name=result.name,
            products=[OfferedProductResponse.from_result(product) for product in result.products],
        )


class UnitMenuResponse(BaseModel):
    """O cardápio de uma unidade, na ordem de exibição."""

    groups: list[MenuGroupResponse]

    @classmethod
    def from_result(cls, result: UnitMenuResult) -> "UnitMenuResponse":
        """Do result da application."""
        return cls(groups=[MenuGroupResponse.from_result(group) for group in result.groups])
