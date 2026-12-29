"""Use case: ligar um item de fornecedor a um insumo (Stage 9.4)."""

from restaurant_hub.features.inventory.application.dtos.invoice_commands import (
    LinkSupplierItemCommand,
)
from restaurant_hub.features.inventory.application.dtos.invoice_results import (
    SupplierItemLinkResult,
)
from restaurant_hub.features.inventory.application.dtos.results import to_ingredient_result
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STOCK,
    AccessGuard,
)
from restaurant_hub.features.inventory.application.ports.out.ingredient_repository import (
    IngredientRepository,
)
from restaurant_hub.features.inventory.application.ports.out.supplier_item_link_repository import (
    SupplierItemLinkRepository,
)
from restaurant_hub.features.inventory.application.use_cases._ingredients import (
    existing_ingredient,
)
from restaurant_hub.features.inventory.domain.entities.supplier_item_link import SupplierItemLink
from restaurant_hub.features.inventory.domain.value_objects.conversion_factor import (
    ConversionFactor,
)
from restaurant_hub.features.inventory.domain.value_objects.invoice import SupplierItem


class LinkSupplierItemUseCase:
    """Guarda a ligação para esta nota e as próximas; a anterior do mesmo item é substituída.

    A marca de "não é estoque" também: ligar é a forma de dizer que o item é estoque, afinal.

    O que já entrou não muda: a ligação só vale para a entrada seguinte.
    """

    def __init__(
        self,
        links: SupplierItemLinkRepository,
        ingredients: IngredientRepository,
        guard: AccessGuard,
    ) -> None:
        self._links = links
        self._ingredients = ingredients
        self._guard = guard

    def execute(self, command: LinkSupplierItemCommand) -> SupplierItemLinkResult:
        """Grava e devolve a ligação.

        Raises:
            IngredientNotFoundError: o insumo não existe no restaurante.
            InvalidInvoiceError: fornecedor, código ou unidade fora do que a NF-e admite.
            InvalidConversionFactorError: fator não numérico, não positivo ou com casas demais.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_STOCK,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        ingredient = existing_ingredient(
            self._ingredients, command.tenant_id, command.ingredient_id
        )
        link = SupplierItemLink(
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
            supplier_item=SupplierItem(
                command.supplier_tax_id, command.item_code, command.item_unit
            ),
            ingredient_id=ingredient.id,
            factor=ConversionFactor(command.factor),
        )
        self._links.save(link)
        return SupplierItemLinkResult(
            supplier_tax_id=link.supplier_item.supplier_tax_id,
            item_code=link.supplier_item.code,
            item_unit=link.supplier_item.unit,
            ingredient=to_ingredient_result(ingredient),
            factor=link.factor.value,
        )
