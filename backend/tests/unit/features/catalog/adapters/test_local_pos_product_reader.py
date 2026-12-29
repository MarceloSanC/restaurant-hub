"""O leitor do PDV sobre a fachada real de pos: o que passa e como a falha chega a catalog."""

from datetime import UTC, datetime

import pytest

from restaurant_hub.features.catalog.adapters.out.pos.local_pos_product_reader import (
    LocalPosProductReader,
)
from restaurant_hub.features.catalog.application.errors import (
    PosNotReadyError,
    PosUnavailableError,
    PosUnexpectedAnswerError,
)
from restaurant_hub.features.catalog.application.ports.out.pos_product_reader import PosProduct
from restaurant_hub.features.catalog.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.pos.application import errors
from restaurant_hub.features.pos.application.facade import PosProductFacade
from restaurant_hub.features.pos.application.ports.out.sales_feed import FeedProduct
from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId as PosTenantId
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials
from tests.fakes.features.pos.in_memory_pos_credential_repository import (
    InMemoryPosCredentialRepository,
)
from tests.fakes.features.pos.in_memory_sales_feed import InMemorySalesFeed

pytestmark = pytest.mark.unit


def _reader() -> tuple[LocalPosProductReader, InMemorySalesFeed]:
    keys = PosCredentials("acesso-da-conta", "segredo-da-conta")
    credentials = InMemoryPosCredentialRepository()
    credentials.save(
        PosTenantId("t1"), keys, saved_by="ana", saved_at=datetime(2026, 12, 1, tzinfo=UTC)
    )
    feed = InMemorySalesFeed(accepted=keys)
    return LocalPosProductReader(PosProductFacade(credentials, feed)), feed


def test_traz_os_produtos_do_restaurante_na_ordem_do_pdv() -> None:
    reader, feed = _reader()
    feed.products = [FeedProduct("2", "Pão", active=False), FeedProduct("1", "Café", active=True)]
    assert reader.list_products(TenantId("t1")) == (
        PosProduct("2", "Pão", active=False),
        PosProduct("1", "Café", active=True),
    )


def test_sem_chaves_o_pdv_nem_e_consultado() -> None:
    reader, feed = _reader()
    with pytest.raises(PosNotReadyError, match="não foram gravadas"):
        reader.list_products(TenantId("t2"))
    assert feed.calls == []


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        (errors.SalesFeedCredentialsRefusedError("recusou"), PosNotReadyError),
        (errors.CredentialUnreadableError(), PosNotReadyError),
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
        reader.list_products(TenantId("t1"))
    assert type(raised.value) is expected
    assert str(raised.value) == str(failure)
