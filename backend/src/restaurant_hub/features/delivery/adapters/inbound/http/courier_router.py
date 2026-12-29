"""Rotas **sem login** do BC delivery: o entregador pelo link da saída (ADR 12.4.0001).

A exceção ao ADR 0.0.0005, na forma das de ordering (ADR 11.4.0001): não há token de login, e o
restaurante sai do link gravado, no use case. Nenhuma rota daqui recebe restaurante, unidade ou
saída no endereço.

O valor do link vem no cabeçalho `Courier-Token`, e não na URL, que os servidores gravam em log.
Ausente, ele é um link que não abre nada, com a mesma resposta 404.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, Response

from restaurant_hub.features.delivery.adapters.inbound.http.courier_schemas import (
    CourierOutcomeRequest,
    CourierOutcomeResponse,
    CourierRunResponse,
    NotDeliveredRequest,
)
from restaurant_hub.features.delivery.adapters.inbound.http.dependencies import (
    not_wired,
    validate_identifier,
)
from restaurant_hub.features.delivery.application.dtos.commands import (
    CourierCredential,
    RecordCourierOutcomeCommand,
)
from restaurant_hub.features.delivery.application.dtos.queries import GetCourierRunQuery
from restaurant_hub.features.delivery.application.use_cases.get_courier_run import (
    GetCourierRunUseCase,
)
from restaurant_hub.features.delivery.application.use_cases.record_courier_outcome import (
    RecordCourierOutcomeUseCase,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import DeliveryId
from restaurant_hub.shared.application.network_origin import network_origin


def _no_store(response: Response) -> None:
    """A URL é a mesma para toda saída, e a resposta tem dado de cliente: nada fica em cache."""
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/courier-run", tags=["courier-run"], dependencies=[Depends(_no_store)])


def courier_credential(
    request: Request,
    courier_token: Annotated[str, Header(description="O valor do link da saída.")] = "",
) -> CourierCredential:
    """O valor e a origem. O endereço é o da conexão: cabeçalho de proxy não é lido aqui."""
    peer = request.client
    return CourierCredential(
        token=courier_token, origin=network_origin(None if peer is None else peer.host)
    )


Credential = Annotated[CourierCredential, Depends(courier_credential)]


def _get_get_courier_run() -> GetCourierRunUseCase:
    not_wired("delivery_get_courier_run")


def _get_record_courier_outcome() -> RecordCourierOutcomeUseCase:
    not_wired("delivery_record_courier_outcome")


@router.get("", response_model=CourierRunResponse)
def get_courier_run(
    credential: Credential,
    use_case: Annotated[GetCourierRunUseCase, Depends(_get_get_courier_run)],
) -> CourierRunResponse:
    """As paradas da saída, na ordem, sem login; encerrada a saída, o link não abre mais."""
    return CourierRunResponse.from_result(use_case.execute(GetCourierRunQuery(credential)))


@router.put("/stops/{delivery_id}/outcome", response_model=CourierOutcomeResponse)
def record_courier_outcome(
    delivery_id: str,
    credential: Credential,
    payload: CourierOutcomeRequest,
    use_case: Annotated[RecordCourierOutcomeUseCase, Depends(_get_record_courier_outcome)],
) -> CourierOutcomeResponse:
    """Marca a parada, sem login; repetir o mesmo desfecho responde o mesmo, e outro é 409."""
    result = use_case.execute(
        RecordCourierOutcomeCommand(
            credential=credential,
            delivery_id=DeliveryId(validate_identifier(delivery_id, entity="entrega")),
            reason=payload.reason if isinstance(payload, NotDeliveredRequest) else None,
        )
    )
    return CourierOutcomeResponse.from_result(result)
