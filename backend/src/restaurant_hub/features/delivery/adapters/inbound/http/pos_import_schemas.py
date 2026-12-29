"""Request e response da importação dos pedidos do PDV (Stage 12.5)."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from restaurant_hub.features.delivery.adapters.inbound.http.schemas import DeliveryResponse
from restaurant_hub.features.delivery.application.dtos.pos_import import (
    PosOrdersImportResult,
    SkippedOrderReason,
)


class ImportPosOrdersRequest(BaseModel):
    """O dia dos pedidos: hoje, se ausente, ou ontem, para quem fecha depois da meia-noite."""

    model_config = ConfigDict(extra="forbid")

    day: date | None = None


class SkippedOrderResponse(BaseModel):
    """Um pedido que não virou entrega, e por quê; corrigido no PDV, entra na próxima vez."""

    order_id: str
    ordered_at: datetime
    customer_name: str | None
    reason: SkippedOrderReason


class PosOrdersImportResponse(BaseModel):
    """O que a importação fez.

    `amount_due` das entregas criadas é a soma dos itens no PDV, que não informa se o pedido já foi
    pago nem a taxa de entrega: confira antes de despachar. `cancelled_after_leaving` são as que já
    tinham saído quando a venda foi cancelada no PDV: não mudaram, e pedem que alguém decida.
    """

    day: date
    imported: list[DeliveryResponse]
    cancelled: list[DeliveryResponse]
    cancelled_after_leaving: list[DeliveryResponse]
    skipped: list[SkippedOrderResponse]

    @classmethod
    def from_result(cls, result: PosOrdersImportResult) -> "PosOrdersImportResponse":
        """Result → resposta."""
        return cls(
            day=result.day,
            imported=[DeliveryResponse.from_result(item) for item in result.imported],
            cancelled=[DeliveryResponse.from_result(item) for item in result.cancelled],
            cancelled_after_leaving=[
                DeliveryResponse.from_result(item) for item in result.cancelled_after_leaving
            ],
            skipped=[
                SkippedOrderResponse(
                    order_id=item.order_id,
                    ordered_at=item.ordered_at,
                    customer_name=item.customer_name,
                    reason=item.reason,
                )
                for item in result.skipped
            ],
        )
