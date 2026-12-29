"""O comando `send-table-orders` contra o Postgres e o servidor falso do Eyemobile (Stage 11.5).

Tudo o que roda em produção: a configuração do ambiente, o ator de sistema, a autorização de
identity, os adapters e a gravação. Só o endereço do PDV é local.
"""

import logging
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import Engine, text

from restaurant_hub import cli
from restaurant_hub.composition_root import wire_command_dependencies
from restaurant_hub.features.catalog.adapters.out.postgres.product_repository import (
    PostgresProductRepository,
)
from restaurant_hub.features.catalog.domain.entities.product import Product
from restaurant_hub.features.catalog.domain.value_objects.identifiers import (
    ProductId as CatalogProductId,
)
from restaurant_hub.features.catalog.domain.value_objects.identifiers import (
    TenantId as CatalogTenantId,
)
from restaurant_hub.features.catalog.domain.value_objects.pos_code import PosCode
from restaurant_hub.features.ordering.adapters.out.postgres.dining_table_repository import (
    PostgresDiningTableRepository,
)
from restaurant_hub.features.ordering.adapters.out.postgres.order_repository import (
    PostgresOrderRepository,
)
from restaurant_hub.features.ordering.adapters.out.postgres.table_service_repository import (
    PostgresTableServiceRepository,
)
from restaurant_hub.features.ordering.adapters.out.postgres.till_submission_repository import (
    PostgresTillSubmissionRepository,
)
from restaurant_hub.features.ordering.domain.entities.dining_table import DiningTable
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    DiningTableId,
    OrderId,
    ProductId,
    TableServiceId,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    TenantId as OrderingTenantId,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    UnitId as OrderingUnitId,
)
from restaurant_hub.features.ordering.domain.value_objects.order_author import OrderAuthor
from restaurant_hub.features.ordering.domain.value_objects.order_item import OrderItem
from restaurant_hub.features.ordering.domain.value_objects.price import Price
from restaurant_hub.features.ordering.domain.value_objects.table_code import TableCode
from restaurant_hub.features.ordering.domain.value_objects.till import TillState
from restaurant_hub.features.pos.adapters.out.fernet.credential_cipher import CredentialCipher
from restaurant_hub.features.pos.adapters.out.postgres.pos_credential_repository import (
    PostgresPosCredentialRepository,
)
from restaurant_hub.features.pos.adapters.out.postgres.shop_link_repository import (
    PostgresShopLinkRepository,
)
from restaurant_hub.features.pos.application.ports.out.shop_link_repository import ShopLink
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials
from restaurant_hub.shared.infrastructure.config.settings import Settings
from tests.fakes.features.pos.eyemobile_order_server import OrderState, open_state, order_server
from tests.fakes.features.pos.eyemobile_server import (
    ACCESS_KEY,
    CUSTOMER_MARKS,
    SECRET_KEY,
    ScriptedAnswer,
)
from tests.integration.test_cli import NOW, T1, U1, U2, production

__all__ = ["production"]

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("production")]

_TENANT, _UNIT = OrderingTenantId(T1), OrderingUnitId(U1)
_NOTE = "alergia-que-o-cliente-contou"


@pytest.fixture
def pdv(banco_limpo: Engine, monkeypatch: pytest.MonkeyPatch) -> Iterator[OrderState]:
    """A unidade `u1` ligada ao PDV, e uma mesa com atendimento aberto."""
    server_key = f"teste:{Fernet.generate_key().decode()}"
    PostgresPosCredentialRepository(banco_limpo, CredentialCipher(server_key)).save(
        T1, PosCredentials(ACCESS_KEY, SECRET_KEY), saved_by="ana", saved_at=NOW
    )
    PostgresShopLinkRepository(banco_limpo).save(T1, ShopLink(U1, "loja-1", "Centro", "ana", NOW))
    products = PostgresProductRepository(banco_limpo)
    products.add(
        Product(CatalogProductId("p1"), CatalogTenantId(T1), "Moqueca", pos_code=PosCode("PDV-1"))
    )
    products.add(Product(CatalogProductId("p2"), CatalogTenantId(T1), "Suco"))
    code = TableCode("c" * 22)
    PostgresDiningTableRepository(banco_limpo).add(
        DiningTable(DiningTableId("m1"), _TENANT, _UNIT, "12", code)
    )
    PostgresTableServiceRepository(banco_limpo).open(
        _TENANT,
        _UNIT,
        DiningTableId("m1"),
        lambda table: table.open_service(TableServiceId("s1"), by="ana", at=NOW),
    )
    with order_server(open_state()) as state:
        monkeypatch.setenv("EYEMOBILE_BASE_URL", state.base_url)
        monkeypatch.setenv("POS_CREDENTIAL_KEYS", server_key)
        monkeypatch.setenv("POS_ORDER_SENDING_ENABLED", "true")
        yield state


def _is_connected(unit: str = U1) -> bool:
    """O que o lançamento do pedido pergunta, no grafo de produção: o caixa é o mesmo objeto."""
    commands = wire_command_dependencies(Settings(_env_file=None))  # type: ignore[call-arg]
    till = commands.table_order_sending._send_orders._till
    return till.is_connected(_TENANT, OrderingUnitId(unit))


def _place(engine: Engine, id_: str = "o1", *products: str) -> None:
    items = tuple(
        OrderItem(ProductId(p), p, Price(Decimal("89.90")), 2, _NOTE) for p in products or ("p1",)
    )
    PostgresOrderRepository(engine).place(
        _TENANT,
        _UNIT,
        TableServiceId("s1"),
        lambda service: service.place_order(
            OrderId(id_), author=OrderAuthor.table(), items=items, at=NOW
        ),
        to_till=_is_connected(),
    )


def _state(engine: Engine, id_: str = "o1") -> TillState | None:
    found = PostgresTillSubmissionRepository(engine).find_by_order(_TENANT, _UNIT, OrderId(id_))
    return None if found is None else found.state


def _make_due(engine: Engine) -> None:
    """Adianta a próxima tentativa, no lugar de esperar."""
    with engine.begin() as connection:
        connection.execute(text("UPDATE till_submissions SET due_at = now() WHERE due_at > now()"))


def test_o_pedido_chega_ao_pdv_com_o_que_tem_codigo_e_sem_a_observacao(
    banco_limpo: Engine,
    pdv: OrderState,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    _place(banco_limpo, "o1", "p1", "p2")
    assert pdv.requests == []

    with caplog.at_level(logging.DEBUG):
        assert cli.main(["send-table-orders"]) == 0

    output = capsys.readouterr().out
    assert output.splitlines()[-2:] == [
        "ok restaurante t1, unidade u1: 1 pedido(s) no caixa, 0 esperando, 0 para a equipe ver",
        "Resumo: 1 ok, 0 com falha.",
    ]
    (order,) = pdv.orders
    assert (order["reference_key"], order["comment"]) == ("o1", "Mesa 12")
    assert [(i["product_id"], i["price"]) for i in order["order_items"]] == [("PDV-1", 89.9)]
    assert _state(banco_limpo) is TillState.SENT
    for secret in (ACCESS_KEY, SECRET_KEY, _NOTE, *CUSTOMER_MARKS):
        assert secret not in output + caplog.text + repr(order)

    assert cli.main(["send-table-orders"]) == 0
    assert capsys.readouterr().out == "Resumo: 0 ok, 0 com falha.\n"
    assert pdv.posts == 1


def test_dois_comandos_ao_mesmo_tempo_nao_duplicam(banco_limpo: Engine, pdv: OrderState) -> None:
    ids = [f"o{n}" for n in range(8)]
    for id_ in ids:
        _place(banco_limpo, id_)

    with ThreadPoolExecutor(2) as pool:
        codes = list(pool.map(cli.main, [["send-table-orders"]] * 2))

    assert codes == [0, 0]
    assert sorted(order["reference_key"] for order in pdv.orders) == ids
    assert {_state(banco_limpo, id_) for id_ in ids} == {TillState.SENT}


def test_a_resposta_perdida_fica_visivel_e_o_pedido_nao_vai_de_novo(
    banco_limpo: Engine, pdv: OrderState
) -> None:
    _place(banco_limpo)
    pdv.order_answers = [None]

    assert cli.main(["send-table-orders"]) == 0
    _make_due(banco_limpo)
    assert cli.main(["send-table-orders"]) == 0

    assert (pdv.posts, len(pdv.orders)) == (1, 1)
    assert _state(banco_limpo) is TillState.UNCERTAIN


def test_o_que_com_certeza_nao_entrou_vai_na_tentativa_seguinte(
    banco_limpo: Engine, pdv: OrderState
) -> None:
    _place(banco_limpo)
    pdv.order_answers = [ScriptedAnswer(429)]

    assert cli.main(["send-table-orders"]) == 0
    assert _state(banco_limpo) is TillState.PENDING
    _make_due(banco_limpo)
    assert cli.main(["send-table-orders"]) == 0

    assert (pdv.posts, len(pdv.orders)) == (2, 1)
    assert _state(banco_limpo) is TillState.SENT


@pytest.mark.usefixtures("pdv")
def test_sem_ligacao_ou_com_o_envio_desligado_o_pedido_nao_vira_pendencia(
    banco_limpo: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _is_connected()
    assert not _is_connected(U2)
    monkeypatch.setenv("POS_ORDER_SENDING_ENABLED", "false")

    _place(banco_limpo)

    assert _state(banco_limpo) is None
