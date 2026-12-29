"""Use case: as notas recebidas numa unidade (Stage 9.4)."""

from dataclasses import replace
from typing import Final

from restaurant_hub.features.inventory.application.dtos.invoice_queries import ListInvoicesQuery
from restaurant_hub.features.inventory.application.dtos.invoice_results import (
    ReceivedInvoiceResult,
    to_received_invoice_result,
)
from restaurant_hub.features.inventory.application.errors import InvalidStockRequestError
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STOCK,
    AccessGuard,
)
from restaurant_hub.features.inventory.application.ports.out.author_names import AuthorNames
from restaurant_hub.features.inventory.application.ports.out.invoice_repository import (
    InvoiceRepository,
)

MAX_INVOICES: Final = 200


class ListInvoicesUseCase:
    """As notas da unidade, estornadas inclusive, da mais recente para a mais antiga."""

    def __init__(
        self, invoices: InvoiceRepository, authors: AuthorNames, guard: AccessGuard
    ) -> None:
        self._invoices = invoices
        self._authors = authors
        self._guard = guard

    def execute(self, query: ListInvoicesQuery) -> tuple[ReceivedInvoiceResult, ...]:
        """A página pedida; vazia quando não há nota.

        Raises:
            InvalidStockRequestError: `limit` fora de 1 a 200.
            InvoiceNotFoundError: `before` não é nota da unidade.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            query.actor,
            PERMISSION_MANAGE_STOCK,
            tenant_id=query.tenant_id,
            unit_id=query.unit_id,
        )
        if not 1 <= query.limit <= MAX_INVOICES:
            raise InvalidStockRequestError(f"limit vai de 1 a {MAX_INVOICES}")
        page = [
            to_received_invoice_result(invoice)
            for invoice in self._invoices.list_by_unit(
                query.tenant_id, query.unit_id, before=query.before, limit=query.limit
            )
        ]
        # Uma leitura por página, com quem recebeu e quem estornou (ADR 0.0.0039 §5).
        names = self._authors.names_of(
            query.tenant_id,
            frozenset(
                author
                for invoice in page
                for author in (invoice.received_by, invoice.reversed_by)
                if author is not None
            ),
        )
        return tuple(
            replace(
                invoice,
                received_by_name=names.get(invoice.received_by),
                reversed_by_name=(
                    None if invoice.reversed_by is None else names.get(invoice.reversed_by)
                ),
            )
            for invoice in page
        )
