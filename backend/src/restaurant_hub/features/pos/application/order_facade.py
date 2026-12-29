"""A fachada de pos que envia pedido ao PDV, para ordering (Stage 11.5, ADR 11.5.0001).

Módulo próprio pelo tamanho; os outros bounded contexts a importam de `application/facade.py`, o
único endereço publicado. Entra e sai primitivo, e **não autoriza** (quem consome já autorizou).

- `takes_orders` só lê o banco: serve dentro do pedido da mesa.
- `send_order` **chama a rede**, por até um minuto: nunca dentro de uma transação.
- As chaves não saem daqui.
"""

from restaurant_hub.features.pos.application.errors import (
    CredentialEncryptionNotConfiguredError,
    CredentialUnreadableError,
    PosConnectionMissingError,
    UnitNotLinkedError,
)
from restaurant_hub.features.pos.application.ports.out.order_intake import (
    IntakeAnswer,
    IntakeOutcome,
    IntakeProblem,
    OrderIntake,
    PosOrder,
)
from restaurant_hub.features.pos.application.ports.out.pos_credential_repository import (
    PosCredentialRepository,
)
from restaurant_hub.features.pos.application.ports.out.shop_link_repository import (
    ShopLinkRepository,
)
from restaurant_hub.features.pos.application.use_cases._feed_sales import connection_of
from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId, UnitId


class PosOrderFacade:
    """O envio de pedido ao PDV da unidade, sem autorizar."""

    def __init__(
        self,
        credentials: PosCredentialRepository,
        links: ShopLinkRepository,
        intake: OrderIntake,
        *,
        enabled: bool,
    ) -> None:
        self._credentials = credentials
        self._links = links
        self._intake = intake
        self._enabled = enabled

    def takes_orders(self, tenant_id: str, unit_id: str) -> bool:
        """`True` se o envio está ligado no servidor e a unidade tem chaves e loja."""
        tenant = TenantId(tenant_id)
        return (
            self._enabled
            and self._credentials.find_saved_at(tenant) is not None
            and self._links.find_link(tenant, UnitId(unit_id)) is not None
        )

    def send_order(self, tenant_id: str, unit_id: str, order: PosOrder) -> IntakeAnswer:
        """Entrega o pedido à loja da unidade; a falha volta na resposta (L-OI1).

        A ligação desfeita ou a chave que não abre são `NOT_SENT`: nada saiu daqui.
        """
        if not self._enabled:
            return _not_sent(IntakeProblem.NOT_CONNECTED)
        try:
            keys, shop_id = connection_of(
                self._credentials, self._links, TenantId(tenant_id), UnitId(unit_id)
            )
        except (PosConnectionMissingError, UnitNotLinkedError):
            return _not_sent(IntakeProblem.NOT_CONNECTED)
        except (CredentialUnreadableError, CredentialEncryptionNotConfiguredError):
            return _not_sent(IntakeProblem.KEYS_REFUSED)
        return self._intake.send(keys, shop_id, order)


def _not_sent(problem: IntakeProblem) -> IntakeAnswer:
    return IntakeAnswer(IntakeOutcome.NOT_SENT, problem=problem)
