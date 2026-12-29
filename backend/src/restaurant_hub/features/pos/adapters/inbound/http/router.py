"""Rotas HTTP do BC pos (Stage 10.1).

Adapter fino: a dependência `SalesScope` valida a unidade do path e autoriza; a rota chama **um**
use case e mapeia o result. O tenant sai do escopo autorizado, nunca da requisição (ADR
0.0.0005).

O envio recebe o arquivo como o próprio corpo, sem formulário (ADR 10.1.0002 §1). Não existe rota
que altere uma linha: corrige-se a planilha e envia-se de novo.
"""

from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends

from restaurant_hub.features.pos.adapters.inbound.http.dependencies import (
    CurrentActor,
    SalesFileContent,
    SalesScope,
    not_wired,
)
from restaurant_hub.features.pos.adapters.inbound.http.schemas import (
    DayPath,
    ImportSalesFileResponse,
    MonthText,
    SalesDayResponse,
    SalesMonthResponse,
    to_month,
)
from restaurant_hub.features.pos.application.dtos.commands import ImportSalesFileCommand
from restaurant_hub.features.pos.application.dtos.queries import (
    ReadSalesDayQuery,
    ReadSalesMonthQuery,
)
from restaurant_hub.features.pos.application.use_cases.import_sales_file import (
    ImportSalesFileUseCase,
)
from restaurant_hub.features.pos.application.use_cases.read_sales_day import ReadSalesDayUseCase
from restaurant_hub.features.pos.application.use_cases.read_sales_month import (
    ReadSalesMonthUseCase,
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
