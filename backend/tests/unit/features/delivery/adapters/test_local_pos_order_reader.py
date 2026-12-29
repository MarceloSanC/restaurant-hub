"""O leitor do PDV sobre a fachada real de pos: o que passa e como a falha chega a delivery."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from restaurant_hub.features.delivery.adapters.out.pos.local_pos_order_reader import (
    LocalPosOrderReader,
)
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
from restaurant_hub.features.pos.application import errors
from restaurant_hub.features.pos.application.facade import PosDeliveryOrderFacade
from restaurant_hub.features.pos.application.ports.out.delivery_order_feed import (
    DeliveryOrderState,
    FeedDeliveryOrder,
)
from restaurant_hub.features.pos.application.ports.out.shop_link_repository import ShopLink
from restaurant_hub.features.pos.domain.value_objects import identifiers as pos_ids
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials
from tests.fakes.features.pos.in_memory_delivery_order_feed import InMemoryDeliveryOrderFeed
from tests.fakes.features.pos.in_memory_pos_credential_repository import (
    InMemoryPosCredentialRepository,
)
from tests.fakes.features.pos.in_memory_shop_link_repository import InMemoryShopLinkRepository

pytestmark = pytest.mark.unit

_AT = datetime(2026, 12, 28, 21, tzinfo=UTC)
_T1, _U1 = TenantId("t1"), UnitId("u1")


def _reader() -> tuple[LocalPosOrderReader, InMemoryDeliveryOrderFeed]:
    keys = PosCredentials("acesso-da-conta", "segredo-da-conta")
    credentials, links = InMemoryPosCredentialRepository(), InMemoryShopLinkRepository()
    credentials.save(pos_ids.TenantId("t1"), keys, saved_by="ana", saved_at=_AT)
    links.save(
        pos_ids.TenantId("t1"), ShopLink(pos_ids.UnitId("u1"), "loja-1", "Matriz", "ana", _AT)
    )
    feed = InMemoryDeliveryOrderFeed(accepted=keys, shops={"loja-1", "loja-2"})
    return LocalPosOrderReader(PosDeliveryOrderFacade(credentials, links, feed)), feed


def _read(
    reader: LocalPosOrderReader, tenant: TenantId = _T1, unit: UnitId = _U1
) -> tuple[PosOrder, ...]:
    return reader.list_orders(tenant, unit, _AT, _AT + timedelta(hours=1), UTC)


@pytest.mark.parametrize("state", list(DeliveryOrderState))
def test_traz_os_pedidos_da_loja_da_unidade_com_cada_campo_no_lugar(
    state: DeliveryOrderState,
) -> None:
    reader, feed = _reader()
    order = FeedDeliveryOrder(
        "p1", _AT, _AT + timedelta(hours=2), state, Decimal("9.90"), "Ana", "1", "Rua B", "Portão"
    )
    feed.orders = [("loja-1", order), ("loja-2", order)]

    assert _read(reader) == (
        PosOrder(
            order_id="p1",
            ordered_at=_AT,
            scheduled_for=_AT + timedelta(hours=2),
            state=PosOrderState(state.value),
            amount=Decimal("9.90"),
            customer_name="Ana",
            customer_phone="1",
            address="Rua B",
            note="Portão",
        ),
    )


def test_sem_chaves_e_sem_loja_a_falha_diz_o_que_falta() -> None:
    reader, feed = _reader()

    with pytest.raises(PosKeysNeededError, match="não foram gravadas"):
        _read(reader, tenant=TenantId("t2"))
    with pytest.raises(PosShopNeededError, match="não está ligada a uma loja"):
        _read(reader, unit=UnitId("u2"))
    assert feed.calls == 0


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        (errors.SalesFeedCredentialsRefusedError("recusou"), PosKeysNeededError),
        (errors.CredentialUnreadableError(), PosKeysNeededError),
        (errors.SalesFeedShopNotFoundError(), PosShopNeededError),
        (errors.CredentialEncryptionNotConfiguredError(), PosUnavailableError),
        (errors.SalesFeedBusyError("espere"), PosUnavailableError),
        (errors.SalesFeedUnavailableError("fora do ar"), PosUnavailableError),
        (errors.SalesFeedUnexpectedAnswerError("estranho"), PosUnexpectedAnswerError),
    ],
)
def test_cada_falha_chega_com_a_mensagem_e_o_significado(
    failure: Exception, expected: type[Exception]
) -> None:
    reader, feed = _reader()
    feed.failure = failure

    with pytest.raises(expected) as raised:
        _read(reader)

    assert type(raised.value) is expected
    assert str(raised.value) == str(failure)
