"""Use case: cadastrar um produto do restaurante."""

from restaurant_hub.features.catalog.application.dtos.commands import CreateProductCommand
from restaurant_hub.features.catalog.application.dtos.results import (
    ProductResult,
    to_product_result,
)
from restaurant_hub.features.catalog.application.ports.out.access_guard import (
    PERMISSION_MANAGE_PRODUCTS,
    AccessGuard,
)
from restaurant_hub.features.catalog.application.ports.out.product_repository import (
    ProductRepository,
)
from restaurant_hub.features.catalog.domain.entities.product import Product
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId
from restaurant_hub.features.catalog.domain.value_objects.pos_code import PosCode
from restaurant_hub.shared.application.ports.out.id_generator import IdGenerator


class CreateProductUseCase:
    """Cria o produto, ativo e na primeira versão."""

    def __init__(
        self, products: ProductRepository, guard: AccessGuard, id_generator: IdGenerator
    ) -> None:
        self._products = products
        self._guard = guard
        self._id_generator = id_generator

    def execute(self, command: CreateProductCommand) -> ProductResult:
        """Valida, grava e devolve o produto.

        A unicidade do código não é sondada antes: quem a decide é a gravação (L-PR3), que
        vale também contra outro cadastro simultâneo.

        Raises:
            InvalidProductNameError, InvalidProductGroupError, InvalidPosCodeError: do domínio.
            PosCodeAlreadyUsedError: o código já é de outro produto do restaurante.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize_tenant(
            command.actor, PERMISSION_MANAGE_PRODUCTS, tenant_id=command.tenant_id
        )
        product = Product(
            id=ProductId(str(self._id_generator.next_id())),
            tenant_id=command.tenant_id,
            name=command.name,
            group=command.group,
            pos_code=PosCode(command.pos_code) if command.pos_code is not None else None,
        )
        self._products.add(product)
        return to_product_result(product)
