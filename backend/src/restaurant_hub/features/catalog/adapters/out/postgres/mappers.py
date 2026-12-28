"""Mapeamento domínio↔linha do BC catalog. A volta passa sempre pelo construtor da entidade."""

from typing import Any

from restaurant_hub.features.catalog.domain.entities.product import Product
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId, TenantId
from restaurant_hub.features.catalog.domain.value_objects.pos_code import PosCode

# `sqlalchemy.Row` lido por atributo não é checável pelo mypy: vira `Any` aqui, na fronteira.
Row = Any


def product_to_row(product: Product) -> dict[str, Any]:
    """As colunas do produto."""
    return {
        "id": product.id,
        "tenant_id": product.tenant_id,
        "name": product.name,
        "group_name": product.group,
        "pos_code": product.pos_code.value if product.pos_code is not None else None,
        "active": product.active,
        "version": product.version,
    }


def row_to_product(row: Row) -> Product:
    """O produto da linha, revalidado: linha corrompida levanta ao ser lida."""
    return Product(
        id=ProductId(row.id),
        tenant_id=TenantId(row.tenant_id),
        name=row.name,
        group=row.group_name,
        pos_code=PosCode(row.pos_code) if row.pos_code is not None else None,
        active=row.active,
        version=row.version,
    )
