"""Use case: marcar um item de fornecedor como "não é estoque", ou desfazer a marca (issue #445)."""

from restaurant_hub.features.inventory.application.dtos.invoice_commands import SetNotStockCommand
from restaurant_hub.features.inventory.application.dtos.invoice_results import NotStockResult
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STOCK,
    AccessGuard,
)
from restaurant_hub.features.inventory.application.ports.out.supplier_item_link_repository import (
    SupplierItemLinkRepository,
)
from restaurant_hub.features.inventory.domain.entities.supplier_item_link import NotStockItem
from restaurant_hub.features.inventory.domain.value_objects.invoice import SupplierItem


class SetNotStockUseCase:
    """A marca tem o alcance da ligação e a substitui; desfeita, o item volta a ficar pendente.

    Desfazer não apaga ligação: o item que alguém já ligou a um insumo continua ligado.
    """

    def __init__(self, links: SupplierItemLinkRepository, guard: AccessGuard) -> None:
        self._links = links
        self._guard = guard

    def execute(self, command: SetNotStockCommand) -> NotStockResult:
        """Grava e devolve a escolha; repetir não muda nada.

        Raises:
            InvalidInvoiceError: fornecedor, código ou unidade fora do que a NF-e admite.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_STOCK,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        mark = NotStockItem(
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
            supplier_item=SupplierItem(
                command.supplier_tax_id, command.item_code, command.item_unit
            ),
        )
        self._links.save_mark(mark, marked=command.not_stock)
        return NotStockResult(
            supplier_tax_id=mark.supplier_item.supplier_tax_id,
            item_code=mark.supplier_item.code,
            item_unit=mark.supplier_item.unit,
            not_stock=command.not_stock,
        )
