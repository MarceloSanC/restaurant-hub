"""Rotas HTTP do BC catalog — os produtos (Stages 9.1 e 10.5) e o cardápio (Stage 11.3).

Adapter fino: autentica por `Depends`, valida os identificadores do path, autoriza o restaurante
ou a unidade pelo port, chama **um** use case e mapeia o result. O restaurante sai da
autorização, com o tenant omitido (ADR 0.0.0005): nenhuma rota o nomeia, nenhum schema o aceita.
O use case autoriza de novo; a autorização daqui é defesa em profundidade.

**Não há rota de exclusão** (ADR 9.1.0001): desativar é o `PUT` com `active: false`.

Os provedores `_get_*` são só as chaves de `app.dependency_overrides`.
"""

from typing import Annotated, Final, Never

from fastapi import APIRouter, Depends, Query, status

from restaurant_hub.features.catalog.adapters.inbound.http.dependencies import (
    MANAGE_PRODUCTS_ACCESS,
    OPERATE_MENU_ACCESS,
    CatalogAccessGuard,
    CurrentActor,
    validate_identifier,
)
from restaurant_hub.features.catalog.adapters.inbound.http.schemas import (
    CreateProductRequest,
    EditMenuItemRequest,
    ImportPosProductsRequest,
    MenuItemPageResponse,
    MenuItemResponse,
    PosImportPreviewResponse,
    PosImportResponse,
    ProductPageResponse,
    ProductResponse,
    SetSoldOutRequest,
    UnitMenuResponse,
    UpdateProductRequest,
    to_price_amount,
)
from restaurant_hub.features.catalog.application.dtos.commands import (
    CreateProductCommand,
    EditMenuItemCommand,
    ImportPosProductsCommand,
    NewPosProduct,
    PosProductLink,
    SetSoldOutCommand,
    UpdateProductCommand,
)
from restaurant_hub.features.catalog.application.dtos.queries import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    GetUnitMenuQuery,
    ListMenuItemsQuery,
    ListProductsQuery,
    PreviewPosImportQuery,
)
from restaurant_hub.features.catalog.application.use_cases.create_product import (
    CreateProductUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.edit_menu_item import (
    EditMenuItemUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.get_unit_menu import (
    GetUnitMenuUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.import_pos_products import (
    ImportPosProductsUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.list_menu_items import (
    ListMenuItemsUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.list_products import (
    ListProductsUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.preview_pos_import import (
    PreviewPosImportUseCase,
)
from restaurant_hub.features.catalog.application.use_cases.set_sold_out import SetSoldOutUseCase
from restaurant_hub.features.catalog.application.use_cases.update_product import (
    UpdateProductUseCase,
)
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId, UnitId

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


def _get_preview_pos_import() -> PreviewPosImportUseCase:
    _not_wired("catalog_preview_pos_import")


def _get_import_pos_products() -> ImportPosProductsUseCase:
    _not_wired("catalog_import_pos_products")


def _get_edit_menu_item() -> EditMenuItemUseCase:
    _not_wired("catalog_edit_menu_item")


def _get_get_unit_menu() -> GetUnitMenuUseCase:
    _not_wired("catalog_get_unit_menu")


def _get_list_menu_items() -> ListMenuItemsUseCase:
    _not_wired("catalog_list_menu_items")


def _get_set_sold_out() -> SetSoldOutUseCase:
    _not_wired("catalog_set_sold_out")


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


# ---------------------------------------------------------------------------
# Importação do PDV (Stage 10.5)
# ---------------------------------------------------------------------------


@router.get("/products/pos-import", response_model=PosImportPreviewResponse)
def preview_pos_import(
    actor: CurrentActor,
    guard: CatalogAccessGuard,
    use_case: Annotated[PreviewPosImportUseCase, Depends(_get_preview_pos_import)],
) -> PosImportPreviewResponse:
    """Os produtos do PDV, lidos agora, e o que o cadastro já tem de cada um. Não grava."""
    scope = guard.authorize_tenant(actor, MANAGE_PRODUCTS_ACCESS)
    result = use_case.execute(PreviewPosImportQuery(actor=actor, tenant_id=scope.tenant_id))
    return PosImportPreviewResponse.from_result(result)


@router.post("/products/pos-import", response_model=PosImportResponse)
def import_pos_products(
    payload: ImportPosProductsRequest,
    actor: CurrentActor,
    guard: CatalogAccessGuard,
    use_case: Annotated[ImportPosProductsUseCase, Depends(_get_import_pos_products)],
) -> PosImportResponse:
    """Grava os confirmados; o item que não cabe volta em `skipped`, sem mudar nada."""
    scope = guard.authorize_tenant(actor, MANAGE_PRODUCTS_ACCESS)
    result = use_case.execute(
        ImportPosProductsCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            create=tuple(
                NewPosProduct(pos_code=item.pos_code, name=item.name, group=item.group)
                for item in payload.create
            ),
            link=tuple(
                PosProductLink(
                    pos_code=item.pos_code,
                    product_id=ProductId(validate_identifier(item.product_id, entity="produto")),
                )
                for item in payload.link
            ),
        )
    )
    return PosImportResponse.from_result(result)


# ---------------------------------------------------------------------------
# Cardápio (Stage 11.3)
# ---------------------------------------------------------------------------


@router.get("/menu/items", response_model=MenuItemPageResponse)
def list_menu_items(  # noqa: PLR0913 — as três dependências e os três parâmetros da página
    actor: CurrentActor,
    guard: CatalogAccessGuard,
    use_case: Annotated[ListMenuItemsUseCase, Depends(_get_list_menu_items)],
    include_inactive: Annotated[bool, Query()] = False,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    offset: Annotated[int, Query(ge=0, le=_MAX_OFFSET)] = 0,
) -> MenuItemPageResponse:
    """Os dados de cardápio dos produtos, por nome, inclusive dos que ainda não têm nenhum."""
    scope = guard.authorize_tenant(actor, MANAGE_PRODUCTS_ACCESS)
    result = use_case.execute(
        ListMenuItemsQuery(
            actor=actor,
            tenant_id=scope.tenant_id,
            include_inactive=include_inactive,
            limit=limit,
            offset=offset,
        )
    )
    return MenuItemPageResponse.from_result(result)


@router.put("/menu/items/{product_id}", response_model=MenuItemResponse)
def edit_menu_item(
    product_id: str,
    payload: EditMenuItemRequest,
    actor: CurrentActor,
    guard: CatalogAccessGuard,
    use_case: Annotated[EditMenuItemUseCase, Depends(_get_edit_menu_item)],
) -> MenuItemResponse:
    """Preço, descrição, ordem e presença no cardápio, para todas as unidades; 409 se mudou."""
    identifier = validate_identifier(product_id, entity="produto")
    scope = guard.authorize_tenant(actor, MANAGE_PRODUCTS_ACCESS)
    result = use_case.execute(
        EditMenuItemCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            product_id=ProductId(identifier),
            price=to_price_amount(payload.price),
            description=payload.description,
            position=payload.position,
            on_menu=payload.on_menu,
            expected_version=payload.expected_version,
        )
    )
    return MenuItemResponse.from_result(result)


@router.get("/units/{unit_id}/menu", response_model=UnitMenuResponse)
def get_unit_menu(
    unit_id: str,
    actor: CurrentActor,
    guard: CatalogAccessGuard,
    use_case: Annotated[GetUnitMenuUseCase, Depends(_get_get_unit_menu)],
) -> UnitMenuResponse:
    """O que está à venda na unidade, agrupado, com o esgotado marcado."""
    unit = validate_identifier(unit_id, entity="unidade")
    scope = guard.authorize(actor, OPERATE_MENU_ACCESS, unit_id=unit)
    result = use_case.execute(
        GetUnitMenuQuery(actor=actor, tenant_id=scope.tenant_id, unit_id=UnitId(unit))
    )
    return UnitMenuResponse.from_result(result)


@router.put("/units/{unit_id}/menu/{product_id}/sold-out", status_code=status.HTTP_204_NO_CONTENT)
def set_sold_out(  # noqa: PLR0913 — os dois identificadores, o corpo e as três dependências
    unit_id: str,
    product_id: str,
    payload: SetSoldOutRequest,
    actor: CurrentActor,
    guard: CatalogAccessGuard,
    use_case: Annotated[SetSoldOutUseCase, Depends(_get_set_sold_out)],
) -> None:
    """Marca ou desmarca o produto como esgotado, só nesta unidade; repetir não muda nada."""
    unit = validate_identifier(unit_id, entity="unidade")
    product = validate_identifier(product_id, entity="produto")
    scope = guard.authorize(actor, OPERATE_MENU_ACCESS, unit_id=unit)
    use_case.execute(
        SetSoldOutCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            product_id=ProductId(product),
            sold_out=payload.sold_out,
        )
    )
