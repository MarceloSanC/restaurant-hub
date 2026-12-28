"""Schemas Pydantic do BC catalog. Pydantic vive só aqui (LAYOUT §7).

Nenhum request tem o restaurante: ele vem do token (ADR 0.0.0005). Os limites de texto são do
domínio, que responde com a regra violada; aqui só se confere a forma.
"""

from pydantic import BaseModel, Field, StrictBool, StrictInt

from restaurant_hub.features.catalog.application.dtos.results import (
    ProductPageResult,
    ProductResult,
)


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
