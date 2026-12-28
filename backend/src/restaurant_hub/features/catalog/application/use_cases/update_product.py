"""Use case: editar um produto, inclusive desativar e reativar (ADR 9.1.0001)."""

from restaurant_hub.features.catalog.application.dtos.commands import UpdateProductCommand
from restaurant_hub.features.catalog.application.dtos.results import (
    ProductResult,
    to_product_result,
)
from restaurant_hub.features.catalog.application.errors import (
    ProductNotFoundError,
    ProductVersionConflictError,
)
from restaurant_hub.features.catalog.application.ports.out.access_guard import (
    PERMISSION_MANAGE_PRODUCTS,
    AccessGuard,
)
from restaurant_hub.features.catalog.application.ports.out.product_repository import (
    ProductRepository,
)
from restaurant_hub.features.catalog.domain.value_objects.pos_code import PosCode


class UpdateProductUseCase:
    """Substitui o cadastro do produto sobre a versão que o editor viu."""

    def __init__(self, products: ProductRepository, guard: AccessGuard) -> None:
        self._products = products
        self._guard = guard

    def execute(self, command: UpdateProductCommand) -> ProductResult:
        """Grava o cadastro novo e devolve o produto com a versão nova.

        A versão é conferida duas vezes: aqui, contra a leitura, e na gravação (L-PR4), que
        pega a edição que entrou entre uma e outra.

        Raises:
            ProductNotFoundError: id inexistente no restaurante.
            ProductVersionConflictError: a versão gravada não é a esperada.
            InvalidProductNameError, InvalidProductGroupError, InvalidPosCodeError: do domínio.
            PosCodeAlreadyUsedError: o código já é de outro produto do restaurante.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize_tenant(
            command.actor, PERMISSION_MANAGE_PRODUCTS, tenant_id=command.tenant_id
        )
        product = self._products.find_by_id(command.tenant_id, command.product_id)
        if product is None:
            raise ProductNotFoundError(command.product_id)
        if product.version != command.expected_version:
            raise ProductVersionConflictError(command.expected_version, product.version)
        edited = product.edit(
            name=command.name,
            group=command.group,
            pos_code=PosCode(command.pos_code) if command.pos_code is not None else None,
            active=command.active,
        )
        self._products.update(edited)
        return to_product_result(edited)
