"""Rotas HTTP do BC pos (Stages 10.1 e 10.3).

Adapter fino: a dependência de escopo valida a unidade do path e autoriza; a rota chama **um**
use case e mapeia o result. O tenant sai do escopo autorizado, nunca da requisição (ADR
0.0.0005).

O envio recebe o arquivo como o próprio corpo, sem formulário (ADR 10.1.0002 §1). Não existe rota
que altere uma linha: corrige-se a planilha e envia-se de novo.

A ligação com o PDV (Stage 10.3) é do dono; a sincronização, de quem gerencia a venda da unidade
(ADR 10.3.0002). As rotas são síncronas: a espera pelo PDV ocupa uma thread, e não o laço de
eventos.
"""

from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, status

from restaurant_hub.features.pos.adapters.inbound.http.dependencies import (
    ConnectionScope,
    CurrentActor,
    SalesFileContent,
    SalesScope,
    UnitLinkScope,
    not_wired,
)
from restaurant_hub.features.pos.adapters.inbound.http.schemas import (
    DayPath,
    ImportSalesFileResponse,
    LinkUnitShopRequest,
    MonthText,
    PosConnectionResponse,
    PosShopsResponse,
    SalesDayResponse,
    SalesMonthResponse,
    SavePosCredentialsRequest,
    ShopLinkResponse,
    SyncSalesRequest,
    SyncSalesResponse,
    to_month,
)
from restaurant_hub.features.pos.application.dtos.commands import (
    DeletePosCredentialsCommand,
    ImportSalesFileCommand,
    LinkUnitShopCommand,
    SavePosCredentialsCommand,
    SyncSalesCommand,
    UnlinkUnitShopCommand,
)
from restaurant_hub.features.pos.application.dtos.queries import (
    ListPosShopsQuery,
    ReadPosConnectionQuery,
    ReadSalesDayQuery,
    ReadSalesMonthQuery,
)
from restaurant_hub.features.pos.application.use_cases.delete_pos_credentials import (
    DeletePosCredentialsUseCase,
)
from restaurant_hub.features.pos.application.use_cases.import_sales_file import (
    ImportSalesFileUseCase,
)
from restaurant_hub.features.pos.application.use_cases.link_unit_shop import (
    LinkUnitShopUseCase,
)
from restaurant_hub.features.pos.application.use_cases.list_pos_shops import (
    ListPosShopsUseCase,
)
from restaurant_hub.features.pos.application.use_cases.read_pos_connection import (
    ReadPosConnectionUseCase,
)
from restaurant_hub.features.pos.application.use_cases.read_sales_day import ReadSalesDayUseCase
from restaurant_hub.features.pos.application.use_cases.read_sales_month import (
    ReadSalesMonthUseCase,
)
from restaurant_hub.features.pos.application.use_cases.save_pos_credentials import (
    SavePosCredentialsUseCase,
)
from restaurant_hub.features.pos.application.use_cases.sync_sales import (
    SyncSalesUseCase,
)
from restaurant_hub.features.pos.application.use_cases.unlink_unit_shop import (
    UnlinkUnitShopUseCase,
)

router = APIRouter(tags=["pos"])

# O corpo é lido por dependência, em pedaços, e por isso o FastAPI não o descobre sozinho.
_CSV_BODY: Final[dict[str, Any]] = {
    "requestBody": {
        "required": True,
        "content": {"text/csv": {"schema": {"type": "string", "format": "binary"}}},
    }
}


def _get_import_sales_file() -> ImportSalesFileUseCase:
    not_wired("pos_import_sales_file")


def _get_read_sales_day() -> ReadSalesDayUseCase:
    not_wired("pos_read_sales_day")


def _get_read_sales_month() -> ReadSalesMonthUseCase:
    not_wired("pos_read_sales_month")


def _get_delete_pos_credentials() -> DeletePosCredentialsUseCase:
    not_wired("pos_delete_pos_credentials")


def _get_link_unit_shop() -> LinkUnitShopUseCase:
    not_wired("pos_link_unit_shop")


def _get_list_pos_shops() -> ListPosShopsUseCase:
    not_wired("pos_list_pos_shops")


def _get_read_pos_connection() -> ReadPosConnectionUseCase:
    not_wired("pos_read_pos_connection")


def _get_save_pos_credentials() -> SavePosCredentialsUseCase:
    not_wired("pos_save_pos_credentials")


def _get_sync_sales() -> SyncSalesUseCase:
    not_wired("pos_sync_sales")


def _get_unlink_unit_shop() -> UnlinkUnitShopUseCase:
    not_wired("pos_unlink_unit_shop")


@router.post(
    "/units/{unit_id}/sales/imports",
    response_model=ImportSalesFileResponse,
    openapi_extra=_CSV_BODY,
)
def import_sales_file(
    actor: CurrentActor,
    scope: SalesScope,
    content: SalesFileContent,
    use_case: Annotated[ImportSalesFileUseCase, Depends(_get_import_sales_file)],
) -> ImportSalesFileResponse:
    """Grava a venda dos dias do arquivo; o dia que já existia é substituído.

    200, e não 201: enviar o mesmo arquivo de novo deixa a mesma venda.
    """
    result = use_case.execute(
        ImportSalesFileCommand(
            actor=actor, tenant_id=scope.tenant_id, unit_id=scope.unit_id, content=content
        )
    )
    return ImportSalesFileResponse.from_result(result)


@router.get("/units/{unit_id}/sales/days/{day}", response_model=SalesDayResponse)
def read_sales_day(
    day: DayPath,
    actor: CurrentActor,
    scope: SalesScope,
    use_case: Annotated[ReadSalesDayUseCase, Depends(_get_read_sales_day)],
) -> SalesDayResponse:
    """O que foi vendido no dia e o total; 404 se ninguém importou o dia."""
    result = use_case.execute(
        ReadSalesDayQuery(actor=actor, tenant_id=scope.tenant_id, unit_id=scope.unit_id, day=day)
    )
    return SalesDayResponse.from_result(result)


@router.get("/units/{unit_id}/sales", response_model=SalesMonthResponse)
def read_sales_month(
    month: MonthText,
    actor: CurrentActor,
    scope: SalesScope,
    use_case: Annotated[ReadSalesMonthUseCase, Depends(_get_read_sales_month)],
) -> SalesMonthResponse:
    """O total do mês e o de cada dia importado."""
    result = use_case.execute(
        ReadSalesMonthQuery(
            actor=actor, tenant_id=scope.tenant_id, unit_id=scope.unit_id, month=to_month(month)
        )
    )
    return SalesMonthResponse.from_result(result)


@router.get("/pos/connection", response_model=PosConnectionResponse)
def read_pos_connection(
    actor: CurrentActor,
    scope: ConnectionScope,
    use_case: Annotated[ReadPosConnectionUseCase, Depends(_get_read_pos_connection)],
) -> PosConnectionResponse:
    """Se há chaves do PDV, desde quando, e a loja de cada unidade."""
    result = use_case.execute(ReadPosConnectionQuery(actor=actor, tenant_id=scope.tenant_id))
    return PosConnectionResponse.from_result(result)


@router.put("/pos/connection/credentials", status_code=status.HTTP_204_NO_CONTENT)
def save_pos_credentials(
    payload: SavePosCredentialsRequest,
    actor: CurrentActor,
    scope: ConnectionScope,
    use_case: Annotated[SavePosCredentialsUseCase, Depends(_get_save_pos_credentials)],
) -> None:
    """Grava as chaves do PDV, cifradas, no lugar das anteriores."""
    use_case.execute(
        SavePosCredentialsCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            access_key=payload.access_key.get_secret_value(),
            secret_key=payload.secret_key.get_secret_value(),
        )
    )


@router.delete("/pos/connection/credentials", status_code=status.HTTP_204_NO_CONTENT)
def delete_pos_credentials(
    actor: CurrentActor,
    scope: ConnectionScope,
    use_case: Annotated[DeletePosCredentialsUseCase, Depends(_get_delete_pos_credentials)],
) -> None:
    """Apaga as chaves do PDV, se houver; a venda gravada e as ligações ficam."""
    use_case.execute(DeletePosCredentialsCommand(actor=actor, tenant_id=scope.tenant_id))


@router.get("/pos/shops", response_model=PosShopsResponse)
def list_pos_shops(
    actor: CurrentActor,
    scope: ConnectionScope,
    use_case: Annotated[ListPosShopsUseCase, Depends(_get_list_pos_shops)],
) -> PosShopsResponse:
    """As lojas da conta do restaurante, lidas agora no PDV."""
    result = use_case.execute(ListPosShopsQuery(actor=actor, tenant_id=scope.tenant_id))
    return PosShopsResponse.from_result(result)


@router.put("/units/{unit_id}/pos-shop", response_model=ShopLinkResponse)
def link_unit_shop(
    payload: LinkUnitShopRequest,
    actor: CurrentActor,
    scope: UnitLinkScope,
    use_case: Annotated[LinkUnitShopUseCase, Depends(_get_link_unit_shop)],
) -> ShopLinkResponse:
    """Liga a unidade a uma loja do PDV, no lugar da anterior."""
    result = use_case.execute(
        LinkUnitShopCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=scope.unit_id,
            shop_id=payload.shop_id,
        )
    )
    return ShopLinkResponse.from_result(result)


@router.delete("/units/{unit_id}/pos-shop", status_code=status.HTTP_204_NO_CONTENT)
def unlink_unit_shop(
    actor: CurrentActor,
    scope: UnitLinkScope,
    use_case: Annotated[UnlinkUnitShopUseCase, Depends(_get_unlink_unit_shop)],
) -> None:
    """Desfaz a ligação da unidade, se houver; a venda gravada fica."""
    use_case.execute(
        UnlinkUnitShopCommand(actor=actor, tenant_id=scope.tenant_id, unit_id=scope.unit_id)
    )


@router.post("/units/{unit_id}/sales/syncs", response_model=SyncSalesResponse)
def sync_sales(
    payload: SyncSalesRequest,
    actor: CurrentActor,
    scope: SalesScope,
    use_case: Annotated[SyncSalesUseCase, Depends(_get_sync_sales)],
) -> SyncSalesResponse:
    """Busca no PDV a venda dos dias pedidos e grava; o dia que já existia é substituído.

    200, e não 201: sincronizar de novo deixa a mesma venda.
    """
    result = use_case.execute(
        SyncSalesCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=scope.unit_id,
            first_day=payload.first_day,
            last_day=payload.last_day,
        )
    )
    return SyncSalesResponse.from_result(result)
