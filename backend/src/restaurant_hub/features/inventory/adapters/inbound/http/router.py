"""Rotas HTTP do BC inventory (Stage 9.2); as da nota de compra moram em `invoices_router.py`.

Adapter fino: valida identificadores, autoriza a permissão na unidade do path, converte o
corpo, chama **um** use case e mapeia o result. O tenant de todo command sai do escopo
autorizado, nunca da requisição (ADR 0.0.0005), e a unidade é a do path (ADR 3.6.0001).

O livro é endereçado por insumo dentro da unidade
(`/units/{unit_id}/stock/{ingredient_id}`), e cada tipo de lançamento tem a sua rota de
criação: não existe rota que altere ou apague lançamento.

Renomear insumo mora fora de `/units` porque o alvo é o restaurante inteiro (ADR 9.2.0002).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from restaurant_hub.features.inventory.adapters.inbound.http.dependencies import (
    CurrentActor,
    InventoryAccessGuard,
    not_wired,
    validate_identifier,
)
from restaurant_hub.features.inventory.adapters.inbound.http.schemas import (
    CreateIngredientRequest,
    EntryNumber,
    IngredientResponse,
    RecordCountRequest,
    RecordMovementRequest,
    RenameIngredientRequest,
    ReverseEntryRequest,
    StockEntryResponse,
    StockItemResponse,
    to_quantity,
)
from restaurant_hub.features.inventory.application.dtos.commands import (
    CreateIngredientCommand,
    DeleteIngredientCommand,
    RecordCountCommand,
    RecordLossCommand,
    RecordReceiptCommand,
    RenameIngredientCommand,
    ReverseEntryCommand,
)
from restaurant_hub.features.inventory.application.dtos.queries import (
    ListStockEntriesQuery,
    ListStockQuery,
)
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STOCK,
    PERMISSION_MANAGE_TENANT,
)
from restaurant_hub.features.inventory.application.use_cases.create_ingredient import (
    CreateIngredientUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.delete_ingredient import (
    DeleteIngredientUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.list_stock import (
    ListStockUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.list_stock_entries import (
    ListStockEntriesUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.record_count import (
    RecordCountUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.record_loss import (
    RecordLossUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.record_receipt import (
    RecordReceiptUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.rename_ingredient import (
    RenameIngredientUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.reverse_entry import (
    ReverseEntryUseCase,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import IngredientId, UnitId

router = APIRouter(tags=["inventory"])

_UNIT = "unidade"
_INGREDIENT = "insumo"


def _get_create_ingredient() -> CreateIngredientUseCase:
    not_wired("inventory_create_ingredient")


def _get_delete_ingredient() -> DeleteIngredientUseCase:
    not_wired("inventory_delete_ingredient")


def _get_list_stock() -> ListStockUseCase:
    not_wired("inventory_list_stock")


def _get_list_stock_entries() -> ListStockEntriesUseCase:
    not_wired("inventory_list_stock_entries")


def _get_record_count() -> RecordCountUseCase:
    not_wired("inventory_record_count")


def _get_record_loss() -> RecordLossUseCase:
    not_wired("inventory_record_loss")


def _get_record_receipt() -> RecordReceiptUseCase:
    not_wired("inventory_record_receipt")


def _get_rename_ingredient() -> RenameIngredientUseCase:
    not_wired("inventory_rename_ingredient")


def _get_reverse_entry() -> ReverseEntryUseCase:
    not_wired("inventory_reverse_entry")


# ---------------------------------------------------------------------------
# Insumos do restaurante
# ---------------------------------------------------------------------------


@router.post(
    "/units/{unit_id}/ingredients",
    response_model=IngredientResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_ingredient(
    unit_id: str,
    payload: CreateIngredientRequest,
    actor: CurrentActor,
    guard: InventoryAccessGuard,
    use_case: Annotated[CreateIngredientUseCase, Depends(_get_create_ingredient)],
) -> IngredientResponse:
    """Cadastra um insumo do restaurante; ele passa a valer em todas as unidades."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    scope = guard.authorize(actor, PERMISSION_MANAGE_STOCK, unit_id=unit)
    result = use_case.execute(
        CreateIngredientCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            name=payload.name,
            measure=payload.measure,
        )
    )
    return IngredientResponse.from_result(result)


@router.patch("/ingredients/{ingredient_id}", response_model=IngredientResponse)
def rename_ingredient(
    ingredient_id: str,
    payload: RenameIngredientRequest,
    actor: CurrentActor,
    guard: InventoryAccessGuard,
    use_case: Annotated[RenameIngredientUseCase, Depends(_get_rename_ingredient)],
) -> IngredientResponse:
    """Renomeia o insumo em todas as unidades — só o dono."""
    ingredient = validate_identifier(ingredient_id, entity=_INGREDIENT)
    scope = guard.authorize_tenant(actor, PERMISSION_MANAGE_TENANT)
    result = use_case.execute(
        RenameIngredientCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            ingredient_id=IngredientId(ingredient),
            name=payload.name,
        )
    )
    return IngredientResponse.from_result(result)


@router.delete(
    "/units/{unit_id}/ingredients/{ingredient_id}", status_code=status.HTTP_204_NO_CONTENT
)
def delete_ingredient(
    unit_id: str,
    ingredient_id: str,
    actor: CurrentActor,
    guard: InventoryAccessGuard,
    use_case: Annotated[DeleteIngredientUseCase, Depends(_get_delete_ingredient)],
) -> None:
    """Apaga o insumo sem lançamentos em nenhuma unidade; com algum, 409."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    ingredient = validate_identifier(ingredient_id, entity=_INGREDIENT)
    scope = guard.authorize(actor, PERMISSION_MANAGE_STOCK, unit_id=unit)
    use_case.execute(
        DeleteIngredientCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            ingredient_id=IngredientId(ingredient),
        )
    )


# ---------------------------------------------------------------------------
# Saldo e histórico da unidade
# ---------------------------------------------------------------------------


@router.get("/units/{unit_id}/stock", response_model=list[StockItemResponse])
def list_stock(
    unit_id: str,
    actor: CurrentActor,
    guard: InventoryAccessGuard,
    use_case: Annotated[ListStockUseCase, Depends(_get_list_stock)],
) -> list[StockItemResponse]:
    """Todo insumo do restaurante, com o saldo na unidade."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    scope = guard.authorize(actor, PERMISSION_MANAGE_STOCK, unit_id=unit)
    result = use_case.execute(
        ListStockQuery(actor=actor, tenant_id=scope.tenant_id, unit_id=UnitId(unit))
    )
    return [StockItemResponse.from_result(item) for item in result]


@router.get(
    "/units/{unit_id}/stock/{ingredient_id}/entries", response_model=list[StockEntryResponse]
)
def list_stock_entries(  # noqa: PLR0913 — endereço (2) + página (2) + ator, guard e use case
    unit_id: str,
    ingredient_id: str,
    actor: CurrentActor,
    guard: InventoryAccessGuard,
    use_case: Annotated[ListStockEntriesUseCase, Depends(_get_list_stock_entries)],
    before: Annotated[EntryNumber | None, Query()] = None,
    limit: int = 50,
) -> list[StockEntryResponse]:
    """O histórico, do mais recente; `before` é o menor número da página anterior."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    ingredient = validate_identifier(ingredient_id, entity=_INGREDIENT)
    scope = guard.authorize(actor, PERMISSION_MANAGE_STOCK, unit_id=unit)
    result = use_case.execute(
        ListStockEntriesQuery(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            ingredient_id=IngredientId(ingredient),
            before=before,
            limit=limit,
        )
    )
    return [StockEntryResponse.from_result(entry) for entry in result]


# ---------------------------------------------------------------------------
# Lançamentos
# ---------------------------------------------------------------------------


@router.post(
    "/units/{unit_id}/stock/{ingredient_id}/receipts",
    response_model=StockEntryResponse,
    status_code=status.HTTP_201_CREATED,
)
def record_receipt(  # noqa: PLR0913 — endereço (2) + corpo + ator, guard e use case
    unit_id: str,
    ingredient_id: str,
    payload: RecordMovementRequest,
    actor: CurrentActor,
    guard: InventoryAccessGuard,
    use_case: Annotated[RecordReceiptUseCase, Depends(_get_record_receipt)],
) -> StockEntryResponse:
    """Entrada manual."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    ingredient = validate_identifier(ingredient_id, entity=_INGREDIENT)
    scope = guard.authorize(actor, PERMISSION_MANAGE_STOCK, unit_id=unit)
    result = use_case.execute(
        RecordReceiptCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            ingredient_id=IngredientId(ingredient),
            quantity=to_quantity(payload.quantity),
            note=payload.note,
        )
    )
    return StockEntryResponse.from_result(result)


@router.post(
    "/units/{unit_id}/stock/{ingredient_id}/losses",
    response_model=StockEntryResponse,
    status_code=status.HTTP_201_CREATED,
)
def record_loss(  # noqa: PLR0913 — endereço (2) + corpo + ator, guard e use case
    unit_id: str,
    ingredient_id: str,
    payload: RecordMovementRequest,
    actor: CurrentActor,
    guard: InventoryAccessGuard,
    use_case: Annotated[RecordLossUseCase, Depends(_get_record_loss)],
) -> StockEntryResponse:
    """Perda; o saldo pode ficar negativo, e a resposta avisa."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    ingredient = validate_identifier(ingredient_id, entity=_INGREDIENT)
    scope = guard.authorize(actor, PERMISSION_MANAGE_STOCK, unit_id=unit)
    result = use_case.execute(
        RecordLossCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            ingredient_id=IngredientId(ingredient),
            quantity=to_quantity(payload.quantity),
            note=payload.note,
        )
    )
    return StockEntryResponse.from_result(result)


@router.post(
    "/units/{unit_id}/stock/{ingredient_id}/counts",
    response_model=StockEntryResponse,
    status_code=status.HTTP_201_CREATED,
)
def record_count(  # noqa: PLR0913 — endereço (2) + corpo + ator, guard e use case
    unit_id: str,
    ingredient_id: str,
    payload: RecordCountRequest,
    actor: CurrentActor,
    guard: InventoryAccessGuard,
    use_case: Annotated[RecordCountUseCase, Depends(_get_record_count)],
) -> StockEntryResponse:
    """Contagem; o saldo passa a ser o contado."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    ingredient = validate_identifier(ingredient_id, entity=_INGREDIENT)
    scope = guard.authorize(actor, PERMISSION_MANAGE_STOCK, unit_id=unit)
    result = use_case.execute(
        RecordCountCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            ingredient_id=IngredientId(ingredient),
            counted_quantity=to_quantity(payload.counted_quantity),
            note=payload.note,
        )
    )
    return StockEntryResponse.from_result(result)


@router.post(
    "/units/{unit_id}/stock/{ingredient_id}/reversals",
    response_model=StockEntryResponse,
    status_code=status.HTTP_201_CREATED,
)
def reverse_entry(  # noqa: PLR0913 — endereço (2) + corpo + ator, guard e use case
    unit_id: str,
    ingredient_id: str,
    payload: ReverseEntryRequest,
    actor: CurrentActor,
    guard: InventoryAccessGuard,
    use_case: Annotated[ReverseEntryUseCase, Depends(_get_reverse_entry)],
) -> StockEntryResponse:
    """Estorno de uma entrada ou perda lançada errado."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    ingredient = validate_identifier(ingredient_id, entity=_INGREDIENT)
    scope = guard.authorize(actor, PERMISSION_MANAGE_STOCK, unit_id=unit)
    result = use_case.execute(
        ReverseEntryCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            ingredient_id=IngredientId(ingredient),
            entry_number=payload.entry_number,
            note=payload.note,
        )
    )
    return StockEntryResponse.from_result(result)
