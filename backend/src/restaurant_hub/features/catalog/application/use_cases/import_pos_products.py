"""Use case: trazer para o cadastro os produtos do PDV que a pessoa confirmou."""

from collections.abc import Hashable, Sequence
from typing import Final

from restaurant_hub.features.catalog.application.dtos.commands import ImportPosProductsCommand
from restaurant_hub.features.catalog.application.dtos.results import (
    PosImportResult,
    SkippedPosProductResult,
    to_product_result,
    to_skipped_pos_product_result,
)
from restaurant_hub.features.catalog.application.errors import InvalidPosImportError
from restaurant_hub.features.catalog.application.ports.out.access_guard import (
    PERMISSION_MANAGE_PRODUCTS,
    AccessGuard,
)
from restaurant_hub.features.catalog.application.ports.out.product_repository import (
    ProductRepository,
)
from restaurant_hub.features.catalog.domain.entities.product import Product
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId, TenantId
from restaurant_hub.features.catalog.domain.value_objects.pos_code import PosCode
from restaurant_hub.shared.application.ports.out.id_generator import IdGenerator

# Teto de uma confirmação, que é uma transação só. O tamanho real de um cardápio não foi medido.
MAX_IMPORT_ITEMS: Final = 1000


class ImportPosProductsUseCase:
    """Cadastra os produtos novos e liga o código aos que já existem sem um.

    **Nunca troca nome, grupo nem código que já estão gravados** (ADR 10.5.0001): o item que não
    cabe fica de fora e volta com o motivo, e os demais são gravados.
    """

    def __init__(
        self, products: ProductRepository, guard: AccessGuard, id_generator: IdGenerator
    ) -> None:
        self._products = products
        self._guard = guard
        self._id_generator = id_generator

    def execute(self, command: ImportPosProductsCommand) -> PosImportResult:
        """Grava o que couber numa transação e diz o que aconteceu com cada item.

        Repetir o mesmo pedido não duplica nada: os códigos já têm dono (L-PR3, L-PR6).

        Raises:
            InvalidPosImportError: pedido vazio, grande demais ou com repetição.
            InvalidPosCodeError, InvalidProductNameError, InvalidProductGroupError: do domínio;
                nada é gravado.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize_tenant(
            command.actor, PERMISSION_MANAGE_PRODUCTS, tenant_id=command.tenant_id
        )
        _check_request(command)
        wanted: dict[PosCode, ProductId] = {
            PosCode(item.pos_code): item.product_id for item in command.link
        }
        new = [
            Product(
                id=ProductId(str(self._id_generator.next_id())),
                tenant_id=command.tenant_id,
                name=item.name,
                group=item.group,
                pos_code=PosCode(item.pos_code),
            )
            for item in command.create
        ]
        targets = {
            product.id: product
            for product in self._products.list_by_ids(command.tenant_id, frozenset(wanted.values()))
        }
        linked = [
            target.edit(name=target.name, group=target.group, pos_code=code, active=target.active)
            for code, product_id in wanted.items()
            if (target := targets.get(product_id)) is not None and target.pos_code is None
        ]
        written = self._products.import_products(command.tenant_id, new, linked)
        done = {product.pos_code for product in (*new, *linked) if product.id in written}
        asked: dict[PosCode, ProductId | None] = {
            **{PosCode(item.pos_code): None for item in command.create},
            **wanted,
        }
        return PosImportResult(
            created=tuple(to_product_result(p) for p in new if p.id in written),
            linked=tuple(to_product_result(p) for p in linked if p.id in written),
            skipped=self._explain(
                command.tenant_id, {c: target for c, target in asked.items() if c not in done}
            ),
        )

    def _explain(
        self, tenant_id: TenantId, left_out: dict[PosCode, ProductId | None]
    ) -> tuple[SkippedPosProductResult, ...]:
        """O motivo de cada item que não foi gravado, pelo cadastro de agora."""
        if not left_out:
            return ()
        owners = {
            product.pos_code: product
            for product in self._products.list_by_pos_codes(tenant_id, frozenset(left_out))
        }
        chosen = {
            product.id: product
            for product in self._products.list_by_ids(
                tenant_id, frozenset(target for target in left_out.values() if target is not None)
            )
        }
        return tuple(
            _skipped(code, target, owners.get(code), chosen.get(target) if target else None)
            for code, target in left_out.items()
        )


def _skipped(
    code: PosCode, target: ProductId | None, owner: Product | None, chosen: Product | None
) -> SkippedPosProductResult:
    if owner is not None:
        if owner.id == target:
            return to_skipped_pos_product_result(code.value, "already_linked", owner)
        return to_skipped_pos_product_result(code.value, "code_taken", owner)
    if target is not None and chosen is None:
        return to_skipped_pos_product_result(code.value, "product_not_found", None)
    if chosen is not None and chosen.pos_code is not None:
        return to_skipped_pos_product_result(code.value, "product_has_code", chosen)
    return to_skipped_pos_product_result(code.value, "changed", chosen)


def _check_request(command: ImportPosProductsCommand) -> None:
    codes = [item.pos_code for item in command.create]
    codes += [item.pos_code for item in command.link]
    if not codes:
        raise InvalidPosImportError("nenhum produto escolhido")
    if len(codes) > MAX_IMPORT_ITEMS:
        raise InvalidPosImportError(f"passa de {MAX_IMPORT_ITEMS} produtos")
    if _has_repeated(codes):
        raise InvalidPosImportError("o mesmo código do PDV aparece mais de uma vez")
    if _has_repeated([item.product_id for item in command.link]):
        raise InvalidPosImportError("o mesmo produto foi escolhido para dois códigos")


def _has_repeated(values: Sequence[Hashable]) -> bool:
    return len(set(values)) != len(values)
