"""Os itens da nota com a ligação de cada um — a mesma leitura da prévia e da entrada."""

from dataclasses import dataclass

from restaurant_hub.features.inventory.application.ports.out.ingredient_repository import (
    IngredientRepository,
)
from restaurant_hub.features.inventory.application.ports.out.supplier_item_link_repository import (
    SupplierItemLinkRepository,
)
from restaurant_hub.features.inventory.domain.entities.ingredient import Ingredient
from restaurant_hub.features.inventory.domain.entities.supplier_item_link import SupplierItemLink
from restaurant_hub.features.inventory.domain.exceptions.errors import InvalidQuantityError
from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId, UnitId
from restaurant_hub.features.inventory.domain.value_objects.invoice import (
    InvoiceItem,
    PurchaseInvoice,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Quantity


@dataclass(frozen=True)
class MatchedItem:
    """O item, a ligação com o insumo dela, e o que ele dá na medida do insumo.

    `quantity` é `None` no item pendente: sem ligação, ou com uma que não converte a quantidade
    (o resultado some na medida do insumo, ou passa do máximo). Os dois se resolvem ligando.
    """

    item: InvoiceItem
    link: SupplierItemLink | None
    ingredient: Ingredient | None
    quantity: Quantity | None


def match_items(
    links: SupplierItemLinkRepository,
    ingredients: IngredientRepository,
    tenant_id: TenantId,
    unit_id: UnitId,
    invoice: PurchaseInvoice,
) -> tuple[MatchedItem, ...]:
    """Cada item da nota, na ordem dela, com a ligação que a unidade guardou."""
    known = {
        link.supplier_item: link
        for link in links.list_by_supplier(tenant_id, unit_id, invoice.supplier.tax_id)
    }
    # A ligação antes do cadastro: insumo apagado entre as duas leituras deixa o item pendente.
    registry = {ingredient.id: ingredient for ingredient in ingredients.list_all(tenant_id)}
    matched = []
    for item in invoice.items:
        link = known.get(item.supplier_item)
        ingredient = None if link is None else registry.get(link.ingredient_id)
        if link is None or ingredient is None:
            matched.append(MatchedItem(item, None, None, None))
            continue
        matched.append(MatchedItem(item, link, ingredient, _converted(item, link, ingredient)))
    return tuple(matched)


def _converted(
    item: InvoiceItem, link: SupplierItemLink, ingredient: Ingredient
) -> Quantity | None:
    try:
        return link.factor.convert(item.quantity, ingredient.measure)
    except InvalidQuantityError:
        return None
