"""Rotas HTTP do BC catalog — os produtos vendidos do restaurante (Stage 9.1).

Adapter fino: autentica por `Depends`, valida o identificador do path, autoriza o restaurante
pelo port, chama **um** use case e mapeia o result. O restaurante sai da autorização, com o
tenant omitido (ADR 0.0.0005): nenhuma rota o nomeia, nenhum schema o aceita. O use case
autoriza de novo; a autorização daqui é defesa em profundidade.

**Não há rota de exclusão** (ADR 9.1.0001): desativar é o `PUT` com `active: false`.

Os provedores `_get_*` são só as chaves de `app.dependency_overrides`.
"""

from typing import Annotated, Final, Never

from fastapi import APIRouter, Depends, Query, status

from restaurant_hub.features.catalog.adapters.inbound.http.dependencies import (
    MANAGE_PRODUCTS_ACCESS,
    CatalogAccessGuard,
    CurrentActor,
    validate_identifier,
)
from restaurant_hub.features.catalog.adapters.inbound.http.schemas import (
    CreateProductRequest,
    ProductPageResponse,
    ProductResponse,
    UpdateProductRequest,
)
from restaurant_hub.features.catalog.application.dtos.commands import (
    CreateProductCommand,
    UpdateProductCommand,
)
from restaurant_hub.features.catalog.application.dtos.queries import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    ListProductsQuery,
)
from restaurant_hub.features.catalog.application.use_cases.create_product import (
    CreateProductUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.list_products import (
    ListProductsUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.update_product import (
    UpdateProductUseCase,
)
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId

router = APIRouter(tags=["catalog"])

# Teto do deslocamento: acima do `bigint` do Postgres, a consulta falharia com 500.
_MAX_OFFSET: Final = 1_000_000


def _not_wired(name: str) -> Never:
    raise RuntimeError(
        f"dependência {name!r} não foi conectada pelo composition root — "
        "veja wire_dependencies() e create_app()"
    )


def _get_create_product() -> CreateProductUseCase:
    _not_wired("catalog_create_product")


def _get_list_products() -> ListProductsUseCase:
    _not_wired("catalog_list_products")


def _get_update_product() -> UpdateProductUseCase:
    _not_wired("catalog_update_product")


@router.post("/products", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: CreateProductRequest,
    actor: CurrentActor,
    guard: CatalogAccessGuard,
    use_case: Annotated[CreateProductUseCase, Depends(_get_create_product)],
) -> ProductResponse:
    """Cadastra um produto; 409 se o código do PDV já for de outro."""
    scope = guard.authorize_tenant(actor, MANAGE_PRODUCTS_ACCESS)
    result = use_case.execute(
        CreateProductCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            name=payload.name,
            group=payload.group,
            pos_code=payload.pos_code,
        )
    )
    return ProductResponse.from_result(result)


@router.get("/products", response_model=ProductPageResponse)
def list_products(  # noqa: PLR0913 — as três dependências e os três parâmetros da página
    actor: CurrentActor,
    guard: CatalogAccessGuard,
    use_case: Annotated[ListProductsUseCase, Depends(_get_list_products)],
    include_inactive: Annotated[bool, Query()] = False,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    offset: Annotated[int, Query(ge=0, le=_MAX_OFFSET)] = 0,
) -> ProductPageResponse:
    """Os produtos do restaurante por nome, uma página por vez."""
    scope = guard.authorize_tenant(actor, MANAGE_PRODUCTS_ACCESS)
    result = use_case.execute(
        ListProductsQuery(
            actor=actor,
            tenant_id=scope.tenant_id,
            include_inactive=include_inactive,
            limit=limit,
            offset=offset,
        )
    )
    return ProductPageResponse.from_result(result)


@router.put("/products/{product_id}", response_model=ProductResponse)
def update_product(
    product_id: str,
    payload: UpdateProductRequest,
    actor: CurrentActor,
    guard: CatalogAccessGuard,
    use_case: Annotated[UpdateProductUseCase, Depends(_get_update_product)],
) -> ProductResponse:
    """Substitui o cadastro sobre `expected_version`; 409 se outra edição entrou antes."""
    identifier = validate_identifier(product_id, entity="produto")
    scope = guard.authorize_tenant(actor, MANAGE_PRODUCTS_ACCESS)
    result = use_case.execute(
        UpdateProductCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            product_id=ProductId(identifier),
            name=payload.name,
            group=payload.group,
            pos_code=payload.pos_code,
            active=payload.active,
            expected_version=payload.expected_version,
        )
    )
    return ProductResponse.from_result(result)
