"""Adapter de saída: `PosOrderReader` sobre a fachada de pos.

**A aresta delivery → pos** (ADR 12.5.0001), na forma da de catalog: este pacote é o único de
delivery que importa pos, e só `pos.application.facade`, pelo par nomeado no contrato
`bc-independence`. As mensagens de pos passam adiante: as leis L-FD5 e L-DF4 proíbem nelas a chave e
o dado do cliente.
"""

from datetime import datetime, tzinfo

from restaurant_hub.features.delivery.application.errors import (
    PosKeysNeededError,
    PosShopNeededError,
    PosUnavailableError,
    PosUnexpectedAnswerError,
)
from restaurant_hub.features.delivery.application.ports.out.pos_order_reader import (
    PosOrder,
    PosOrderState,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import TenantId, UnitId
from restaurant_hub.features.pos.application.facade import (
    CredentialEncryptionNotConfiguredError,
    CredentialUnreadableError,
    PosConnectionMissingError,
    PosDeliveryOrderFacade,
    SalesFeedBusyError,
    SalesFeedCredentialsRefusedError,
    SalesFeedError,
    SalesFeedShopNotFoundError,
    SalesFeedUnavailableError,
    UnitNotLinkedError,
)


class LocalPosOrderReader:
    """O `PosOrderReader` sobre a `PosDeliveryOrderFacade`, no mesmo processo."""

    def __init__(self, facade: PosDeliveryOrderFacade) -> None:
        self._facade = facade

    def list_orders(
        self,
        tenant_id: TenantId,
        unit_id: UnitId,
        start: datetime,
        end: datetime,
        timezone: tzinfo,
    ) -> tuple[PosOrder, ...]:
        """Os pedidos do PDV, com a falha traduzida para a língua de delivery."""
        try:
            found = self._facade.list_orders(tenant_id, unit_id, start, end, timezone)
        except (
            PosConnectionMissingError,
            CredentialUnreadableError,
            SalesFeedCredentialsRefusedError,
        ) as error:
            raise PosKeysNeededError(str(error)) from error
        except (UnitNotLinkedError, SalesFeedShopNotFoundError) as error:
            raise PosShopNeededError(str(error)) from error
        except (
            CredentialEncryptionNotConfiguredError,
            SalesFeedBusyError,
            SalesFeedUnavailableError,
        ) as error:
            raise PosUnavailableError(str(error)) from error
        except SalesFeedError as error:
            raise PosUnexpectedAnswerError(str(error)) from error
        return tuple(
            PosOrder(
                order_id=order.order_id,
                ordered_at=order.ordered_at,
                scheduled_for=order.scheduled_for,
                state=PosOrderState(order.state),
                amount=order.amount,
                customer_name=order.customer_name,
                customer_phone=order.customer_phone,
                address=order.address,
                note=order.note,
            )
            for order in found
        )
