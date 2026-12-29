"""Use case: dar entrada numa nota de compra (Stage 9.4)."""

from restaurant_hub.features.inventory.application.dtos.invoice_commands import (
    ReceiveInvoiceCommand,
)
from restaurant_hub.features.inventory.application.dtos.invoice_results import (
    ReceivedInvoiceResult,
    to_received_invoice_result,
)
from restaurant_hub.features.inventory.application.errors import (
    InvoiceAlreadyReceivedError,
    InvoiceItemsPendingError,
)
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
from restaurant_hub.features.inventory.domain.entities.received_invoice import (
    InvoiceLine,
    ReceivedInvoice,
)
from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryStamp
from restaurant_hub.features.inventory.domain.value_objects.invoice_origin import InvoiceId
from restaurant_hub.shared.application.ports.out.clock import Clock
from restaurant_hub.shared.application.ports.out.id_generator import IdGenerator


class ReceiveInvoiceUseCase:
    """Lança a nota inteira no estoque da unidade, ou nada dela.

    O item marcado como não sendo estoque fica guardado na nota e não lança (ADR 9.4.0003).
    """

    def __init__(  # noqa: PLR0913 — cinco ports de saída, o relógio e o gerador de id
        self,
        reader: InvoiceReader,
        invoices: InvoiceRepository,
        links: SupplierItemLinkRepository,
        ingredients: IngredientRepository,
        ids: IdGenerator,
        clock: Clock,
        guard: AccessGuard,
    ) -> None:
        self._reader = reader
        self._invoices = invoices
        self._links = links
        self._ingredients = ingredients
        self._ids = ids
        self._clock = clock
        self._guard = guard

    def execute(self, command: ReceiveInvoiceCommand) -> ReceivedInvoiceResult:
        """Dá entrada e devolve a nota recebida.

        Raises:
            InvoiceTooLargeError: o arquivo passa do limite.
            UnreadableInvoiceError: não é o XML de uma NF-e autorizada.
            InvoiceNotAcceptedError: é NF-e, mas não de compra com valor fiscal.
            InvalidInvoiceError: um dado está fora do que a NF-e admite.
            InvoiceAlreadyReceivedError: a nota já está no estoque do restaurante.
            InvoiceItemsPendingError: há item sem ligação que sirva e sem a marca.
            IngredientNotFoundError: um insumo foi apagado durante a entrada.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        scope = self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_STOCK,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        invoice = self._reader.read(command.content)
        # Só para a mensagem certa: sem isto, a nota repetida com item pendente pediria para
        # ligar o item. A garantia é a do port, dentro da transação (L-NF1).
        if self._invoices.find_active(command.tenant_id, invoice.access_key) is not None:
            raise InvoiceAlreadyReceivedError(invoice.access_key.value)
        matched = match_items(
            self._links, self._ingredients, command.tenant_id, command.unit_id, invoice
        )
        lines = _lines(matched)
        received = ReceivedInvoice(
            id=InvoiceId(str(self._ids.next_id())),
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
            access_key=invoice.access_key,
            supplier=invoice.supplier,
            issued_at=invoice.issued_at,
            received=EntryStamp(scope.user_id, self._clock.now()),
            not_stock_items=tuple(m.item for m in matched if m.not_stock),
        )
        self._invoices.receive(
            received,
            frozenset(line.ingredient_id for line in lines),
            lambda positions: received.enter(lines, positions),
        )
        return to_received_invoice_result(received)


def _lines(matched: tuple[MatchedItem, ...]) -> tuple[InvoiceLine, ...]:
    """As linhas dos itens que são estoque, ou a recusa com os pendentes."""
    pending = [m.item.number for m in matched if m.pending]
    if pending:
        raise InvoiceItemsPendingError(pending)
    return tuple(
        InvoiceLine(m.item.number, m.ingredient.id, m.quantity)
        for m in matched
        if m.ingredient is not None and m.quantity is not None
    )
