"""Rotas **sem login** do BC ordering: o cliente na mesa (Stage 11.4, ADR 11.4.0001).

A exceção ao ADR 0.0.0005: não há token, e o restaurante sai da mesa a que o código pertence, no
use case. Nenhuma rota daqui recebe restaurante, unidade, mesa ou atendimento no endereço.

O código vem no cabeçalho `Table-Code`, e não na URL, que os servidores gravam em log. Ausente, ele
é um código que não é de mesa nenhuma, com a mesma resposta 404.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, Response, status

from restaurant_hub.features.ordering.adapters.inbound.http.dependencies import not_wired
from restaurant_hub.features.ordering.adapters.inbound.http.public_schemas import (
    CustomerMenuResponse,
    CustomerOrderResponse,
    CustomerOrdersResponse,
    PlaceCustomerOrderRequest,
)
from restaurant_hub.features.ordering.application.dtos.commands import (
    OrderLine,
    PlaceCustomerOrderCommand,
    TableCredential,
)
from restaurant_hub.features.ordering.application.dtos.queries import (
    GetCustomerMenuQuery,
    GetCustomerOrdersQuery,
)
from restaurant_hub.features.ordering.application.use_cases.get_customer_menu import (
    GetCustomerMenuUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.get_customer_orders import (
    GetCustomerOrdersUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.place_customer_order import (
    PlaceCustomerOrderUseCase,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    ProductId,
    TableServiceId,
)
from restaurant_hub.shared.application.network_origin import network_origin


def _no_store(response: Response) -> None:
    """A URL é a mesma para toda mesa: um cache não pode servir a de uma a outra."""
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/table-ordering", tags=["table-ordering"], dependencies=[Depends(_no_store)]
)


def table_credential(
    request: Request,
    table_code: Annotated[str, Header(description="O código do QR code da mesa.")] = "",
) -> TableCredential:
    """O código e a origem. O endereço é o da conexão: cabeçalho de proxy não é lido aqui."""
    peer = request.client
    return TableCredential(
        code=table_code, origin=network_origin(None if peer is None else peer.host)
    )


Credential = Annotated[TableCredential, Depends(table_credential)]


def _get_get_customer_menu() -> GetCustomerMenuUseCase:
    not_wired("ordering_get_customer_menu")


def _get_get_customer_orders() -> GetCustomerOrdersUseCase:
    not_wired("ordering_get_customer_orders")


def _get_place_customer_order() -> PlaceCustomerOrderUseCase:
    not_wired("ordering_place_customer_order")


@router.get("/menu", response_model=CustomerMenuResponse)
def get_customer_menu(
    credential: Credential,
    use_case: Annotated[GetCustomerMenuUseCase, Depends(_get_get_customer_menu)],
) -> CustomerMenuResponse:
    """O cardápio da mesa, sem login."""
    return CustomerMenuResponse.from_result(use_case.execute(GetCustomerMenuQuery(credential)))


@router.get("/orders", response_model=CustomerOrdersResponse)
def get_customer_orders(
    credential: Credential,
    use_case: Annotated[GetCustomerOrdersUseCase, Depends(_get_get_customer_orders)],
) -> CustomerOrdersResponse:
    """Os pedidos do atendimento aberto na mesa, sem login."""
    return CustomerOrdersResponse.from_result(use_case.execute(GetCustomerOrdersQuery(credential)))


@router.post("/orders", response_model=CustomerOrderResponse, status_code=status.HTTP_201_CREATED)
def place_customer_order(
    credential: Credential,
    payload: PlaceCustomerOrderRequest,
    use_case: Annotated[PlaceCustomerOrderUseCase, Depends(_get_place_customer_order)],
) -> CustomerOrderResponse:
    """O cliente pede da mesa, sem login; o envio repetido responde com o mesmo pedido."""
    result = use_case.execute(
        PlaceCustomerOrderCommand(
            credential=credential,
            visit_id=TableServiceId(payload.visit_id),
            request_key=str(payload.request_id),
            lines=tuple(
                OrderLine(
                    product_id=ProductId(item.product_id), quantity=item.quantity, note=item.note
                )
                for item in payload.items
            ),
        )
    )
    return CustomerOrderResponse.from_result(result)
