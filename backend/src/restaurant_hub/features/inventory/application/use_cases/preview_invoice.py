"""Use case: mostrar o que uma nota faria no estoque, sem gravar (Stage 9.4)."""

from restaurant_hub.features.inventory.application.dtos.invoice_queries import PreviewInvoiceQuery
from restaurant_hub.features.inventory.application.dtos.invoice_results import (
    InvoiceItemPreviewResult,
    InvoicePreviewResult,
)
from restaurant_hub.features.inventory.application.dtos.results import to_ingredient_result
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STOCK,
    AccessGuard,
)
from restaurant_hub.features.inventory.application.ports.out.ingredient_repository import (
    IngredientRepository,
)
from restaurant_hub.features.inventory.application.ports.out.invoice_reader import InvoiceReader
from restaurant_hub.features.inventory.application.ports.out.invoice_repository import (
    InvoiceRepository,
)
from restaurant_hub.features.inventory.application.ports.out.supplier_item_link_repository import (
    SupplierItemLinkRepository,
)
from restaurant_hub.features.inventory.application.use_cases._invoice_items import (
    MatchedItem,
    match_items,
)


class PreviewInvoiceUseCase:
    """Lê a nota e diz, item a item, o que entraria, o que falta decidir e o que não é estoque."""

    def __init__(
        self,
        reader: InvoiceReader,
        invoices: InvoiceRepository,
        links: SupplierItemLinkRepository,
        ingredients: IngredientRepository,
        guard: AccessGuard,
    ) -> None:
        self._reader = reader
        self._invoices = invoices
        self._links = links
        self._ingredients = ingredients
        self._guard = guard

    def execute(self, query: PreviewInvoiceQuery) -> InvoicePreviewResult:
        """A prévia da nota na unidade.

        Raises:
            InvoiceTooLargeError: o arquivo passa do limite.
            UnreadableInvoiceError: não é o XML de uma NF-e autorizada.
            InvoiceNotAcceptedError: é NF-e, mas não de compra com valor fiscal.
            InvalidInvoiceError: um dado está fora do que a NF-e admite.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            query.actor,
            PERMISSION_MANAGE_STOCK,
            tenant_id=query.tenant_id,
            unit_id=query.unit_id,
        )
        invoice = self._reader.read(query.content)
        active = self._invoices.find_active(query.tenant_id, invoice.access_key)
        matched = match_items(
            self._links, self._ingredients, query.tenant_id, query.unit_id, invoice
        )
        return InvoicePreviewResult(
            access_key=invoice.access_key.value,
            series=invoice.access_key.series,
            number=invoice.access_key.number,
            supplier_tax_id=invoice.supplier.tax_id,
            supplier_name=invoice.supplier.name,
            issued_at=invoice.issued_at,
            already_received=active is not None,
            items=tuple(_to_item_result(item) for item in matched),
        )


def _to_item_result(matched: MatchedItem) -> InvoiceItemPreviewResult:
    item, link, ingredient = matched.item, matched.link, matched.ingredient
    return InvoiceItemPreviewResult(
        item_number=item.number,
        item_code=item.supplier_item.code,
        description=item.description,
        item_unit=item.supplier_item.unit,
        sold_quantity=item.quantity,
        total=item.total,
        ingredient=None if ingredient is None else to_ingredient_result(ingredient),
        factor=None if link is None else link.factor.value,
        quantity=None if matched.quantity is None else matched.quantity.amount,
        pending=matched.pending,
        not_stock=matched.not_stock,
    )
