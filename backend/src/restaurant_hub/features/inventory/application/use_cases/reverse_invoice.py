"""Use case: estornar uma nota de compra inteira (Stage 9.4)."""

from restaurant_hub.features.inventory.application.dtos.invoice_commands import (
    ReverseInvoiceCommand,
)
from restaurant_hub.features.inventory.application.dtos.invoice_results import (
    ReceivedInvoiceResult,
    to_received_invoice_result,
)
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STOCK,
    AccessGuard,
)
from restaurant_hub.features.inventory.application.ports.out.invoice_repository import (
    InvoiceRepository,
)
from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryStamp
from restaurant_hub.shared.application.ports.out.clock import Clock


class ReverseInvoiceUseCase:
    """Tira do livro tudo o que a nota pôs. Depois disso ela pode ser recebida de novo."""

    def __init__(self, invoices: InvoiceRepository, clock: Clock, guard: AccessGuard) -> None:
        self._invoices = invoices
        self._clock = clock
        self._guard = guard

    def execute(self, command: ReverseInvoiceCommand) -> ReceivedInvoiceResult:
        """Estorna e devolve a nota, com quem estornou e quando.

        Raises:
            InvoiceNotFoundError: não existe na unidade.
            InvoiceAlreadyReversedError: já estornada.
            InvoicePrecedesCountError: um insumo dela foi contado depois da entrada.
            InvalidEntryNoteError: observação vazia, longa demais ou com o byte NUL.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        scope = self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_STOCK,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        stamp = EntryStamp(scope.user_id, self._clock.now(), command.note)
        reversed_invoice = self._invoices.reverse(
            command.tenant_id,
            command.unit_id,
            command.invoice_id,
            lambda invoice, histories, positions: invoice.reverse(histories, positions, stamp),
        )
        return to_received_invoice_result(reversed_invoice)
