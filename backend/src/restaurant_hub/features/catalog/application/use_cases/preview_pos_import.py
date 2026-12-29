"""Use case: mostrar os produtos do PDV antes de trazê-los para o cadastro."""

from collections import defaultdict

from restaurant_hub.features.catalog.application.dtos.queries import PreviewPosImportQuery
from restaurant_hub.features.catalog.application.dtos.results import (
    PosImportItemResult,
    to_pos_import_item_result,
)
from restaurant_hub.features.catalog.application.ports.out.access_guard import (
    PERMISSION_MANAGE_PRODUCTS,
    AccessGuard,
)
from restaurant_hub.features.catalog.application.ports.out.pos_product_reader import (
    PosProduct,
    PosProductReader,
)
from restaurant_hub.features.catalog.application.ports.out.product_repository import (
    ProductRepository,
)
from restaurant_hub.features.catalog.domain.entities.product import Product
from restaurant_hub.features.catalog.domain.exceptions.errors import (
    InvalidPosCodeError,
    InvalidProductNameError,
)
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId, TenantId
from restaurant_hub.features.catalog.domain.value_objects.pos_code import PosCode


class PreviewPosImportUseCase:
    """Compara o cadastro do PDV com o do restaurante. Não grava nada."""

    def __init__(
        self, products: ProductRepository, pos_products: PosProductReader, guard: AccessGuard
    ) -> None:
        self._products = products
        self._pos_products = pos_products
        self._guard = guard

    def execute(self, query: PreviewPosImportQuery) -> tuple[PosImportItemResult, ...]:
        """Um item por produto do PDV, na ordem do PDV.

        Raises:
            PosNotReadyError, PosUnavailableError, PosUnexpectedAnswerError: o PDV não entregou.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize_tenant(
            query.actor, PERMISSION_MANAGE_PRODUCTS, tenant_id=query.tenant_id
        )
        # O PDV primeiro: ele demora, e o cadastro lido depois é o mais novo.
        found = self._pos_products.list_products(query.tenant_id)
        stored = self._products.list_by_tenant(
            query.tenant_id, include_inactive=True, limit=None, offset=0
        )
        owners = {p.pos_code.value: p for p in stored if p.pos_code is not None}
        without_code: defaultdict[str, list[Product]] = defaultdict(list)
        for product in stored:
            if product.pos_code is None:
                without_code[_same(product.name)].append(product)
        return tuple(
            to_pos_import_item_result(
                item,
                problem=_problem(query.tenant_id, item),
                owner=owners.get(item.code),
                same_name=tuple(without_code.get(_same(item.name), ())),
            )
            for item in found
        )


def _same(name: str) -> str:
    """O nome para sugerir um par: sem caixa e com os espaços reduzidos."""
    return " ".join(name.split()).casefold()


def _problem(tenant_id: TenantId, item: PosProduct) -> str | None:
    """O que o domínio recusaria ao gravar o item como está."""
    try:
        Product(ProductId("preview"), tenant_id, item.name, None, PosCode(item.code))
    except (InvalidPosCodeError, InvalidProductNameError) as error:
        return str(error)
    return None
