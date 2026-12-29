"""Mapeamento domínio↔linha do BC catalog. A volta passa sempre pelo construtor da entidade."""

from collections.abc import Mapping
from typing import Any

from restaurant_hub.features.catalog.domain.entities.menu_item import MenuItem
from restaurant_hub.features.catalog.domain.entities.product import Product
from restaurant_hub.features.catalog.domain.services.menu import MenuLine
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId, TenantId
from restaurant_hub.features.catalog.domain.value_objects.pos_code import PosCode
from restaurant_hub.features.catalog.domain.value_objects.price import Price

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


def menu_item_to_row(item: MenuItem) -> dict[str, Any]:
    """As colunas do item de cardápio."""
    return {
        "tenant_id": item.tenant_id,
        "product_id": item.product_id,
        "price": item.price.amount if item.price is not None else None,
        "description": item.description,
        "position": item.position,
        "on_menu": item.on_menu,
        "version": item.version,
    }


def row_to_menu_item(row: Row) -> MenuItem:
    """O item da linha de `menu_items`, revalidado."""
    return _menu_item(row._mapping)


def row_to_menu_line(row: Row) -> MenuLine:
    """A linha da junção: o produto, o item (colunas com prefixo `item_`) e o esgotado."""
    prefix = "item_"
    item = {
        name.removeprefix(prefix): value
        for name, value in row._mapping.items()
        if name.startswith(prefix)
    }
    return MenuLine(product=row_to_product(row), item=_menu_item(item), sold_out=row.sold_out)


def _menu_item(columns: Mapping[str, Any]) -> MenuItem:
    price = columns["price"]
    return MenuItem(
        product_id=ProductId(columns["product_id"]),
        tenant_id=TenantId(columns["tenant_id"]),
        price=Price(price) if price is not None else None,
        description=columns["description"],
        position=columns["position"],
        on_menu=columns["on_menu"],
        version=columns["version"],
    )
