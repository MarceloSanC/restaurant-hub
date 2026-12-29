"""Os itens da nota com a ligação ou a marca de cada um — a mesma leitura da prévia e da entrada."""

from dataclasses import dataclass

from restaurant_hub.features.inventory.application.ports.out.ingredient_repository import (
    IngredientRepository,
)
from restaurant_hub.features.inventory.application.ports.out.supplier_item_link_repository import (
    SupplierItemLinkRepository,
)
from restaurant_hub.features.inventory.domain.entities.ingredient import Ingredient
from restaurant_hub.features.inventory.domain.entities.supplier_item_link import (
    NotStockItem,
    SupplierItemLink,
)
from restaurant_hub.features.inventory.domain.exceptions.errors import InvalidQuantityError
from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId, UnitId
from restaurant_hub.features.inventory.domain.value_objects.invoice import (
    InvoiceItem,
    PurchaseInvoice,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Quantity


@dataclass(frozen=True)
class MatchedItem:
    """O item, o que a unidade decidiu sobre ele, e o que ele dá na medida do insumo.

    O item pendente não tem ligação nem marca, ou tem uma ligação que não converte a quantidade (o
    resultado some na medida do insumo, ou passa do máximo). Os dois se resolvem ligando, ou
    marcando o item como não sendo estoque.
    """

    item: InvoiceItem
    link: SupplierItemLink | None
    ingredient: Ingredient | None
    quantity: Quantity | None
    not_stock: bool = False

    @property
    def pending(self) -> bool:
        """Falta alguém decidir; `not_stock` é uma decisão, e a ausência das duas não é."""
        return self.quantity is None and not self.not_stock


def match_items(
    links: SupplierItemLinkRepository,
    ingredients: IngredientRepository,
    tenant_id: TenantId,
    unit_id: UnitId,
    invoice: PurchaseInvoice,
) -> tuple[MatchedItem, ...]:
    """Cada item da nota, na ordem dela, com o que a unidade decidiu."""
    known = {
        decision.supplier_item: decision
        for decision in links.list_by_supplier(tenant_id, unit_id, invoice.supplier.tax_id)
    }
    # A ligação antes do cadastro: insumo apagado entre as duas leituras deixa o item pendente.
    registry = {ingredient.id: ingredient for ingredient in ingredients.list_all(tenant_id)}
    matched = []
    for item in invoice.items:
        decision = known.get(item.supplier_item)
        if isinstance(decision, NotStockItem):
            matched.append(MatchedItem(item, None, None, None, not_stock=True))
            continue
        link = decision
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
