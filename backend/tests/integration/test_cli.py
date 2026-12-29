"""Os comandos agendados contra o Postgres e os servidores falsos do Eyemobile e do RHiD.

Tudo o que roda em produção: a configuração do ambiente, o ator de sistema, a autorização de
identity, os adapters e a gravação. Só os endereços dos dois fornecedores são locais.
"""

import json
import logging
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import Engine, text

from restaurant_hub import cli
from restaurant_hub.composition import timeclock as timeclock_composition
from restaurant_hub.features.identity.adapters.out.postgres.restaurant_repository import (
    PostgresRestaurantRepository,
)
from restaurant_hub.features.identity.adapters.out.postgres.unit_repository import (
    PostgresUnitRepository,
)
from restaurant_hub.features.identity.domain.entities.restaurant import Restaurant
from restaurant_hub.features.identity.domain.entities.unit import Unit
from restaurant_hub.features.identity.domain.value_objects.identifiers import RestaurantId
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    UnitId as IdentityUnitId,
)
from restaurant_hub.features.pos.adapters.out.fernet.credential_cipher import CredentialCipher
from restaurant_hub.features.pos.adapters.out.postgres.pos_credential_repository import (
    PostgresPosCredentialRepository,
)
from restaurant_hub.features.pos.adapters.out.postgres.sales_day_repository import (
    PostgresSalesDayRepository,
)
from restaurant_hub.features.pos.adapters.out.postgres.shop_link_repository import (
    PostgresShopLinkRepository,
)
from restaurant_hub.features.pos.application.ports.out.shop_link_repository import ShopLink
from restaurant_hub.features.pos.domain.entities.sales_day import SalesSource
from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId, UnitId
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials
from restaurant_hub.features.timeclock.adapters.out.controlid.rhid_client import RhidClient
from tests.fakes.features.pos.eyemobile_server import (
    ACCESS_KEY,
    CUSTOMER_MARKS,
    SECRET_KEY,
    EyemobileState,
    eyemobile_server,
    item,
    sale,
    shop,
)
from tests.fakes.features.timeclock import afd_builder as afd
from tests.fakes.features.timeclock.rhid_server import (
    EMAIL,
    EQUIPMENT_ID,
    PASSWORD,
    TOKEN,
    RhidState,
    rhid_server,
)

pytestmark = pytest.mark.integration

T1, T2 = TenantId("t1"), TenantId("t2")
U1, U2, U3 = UnitId("u1"), UnitId("u2"), UnitId("u3")
NOW = datetime.now(UTC)
# Dentro da semana que o comando relê em qualquer hora do teste.
DAY = NOW.date() - timedelta(days=4)
WRONG_KEY = "chave-que-o-pdv-recusa"


@pytest.fixture
def production(
    banco_limpo: Engine, database_url: str, monkeypatch: pytest.MonkeyPatch
) -> pytest.MonkeyPatch:
    """O ambiente de produção, com dois restaurantes no banco."""
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", "segredo-de-teste-com-mais-de-32-caracteres")
    for tenant, units in ((T1, (U1, U2)), (T2, (U3,))):
        restaurant = RestaurantId(tenant)
        PostgresRestaurantRepository(banco_limpo).add(Restaurant(id=restaurant, name=tenant))
        for unit in units:
            PostgresUnitRepository(banco_limpo).add(
                Unit(id=IdentityUnitId(unit), restaurant_id=restaurant, name=unit)
            )
    return monkeypatch


# --- a venda --------------------------------------------------------------------------------


@pytest.fixture
def eyemobile(production: pytest.MonkeyPatch, banco_limpo: Engine) -> Iterator[EyemobileState]:
    """Três unidades ligadas; a do outro restaurante, com chaves que o PDV recusa."""
    server_key = f"teste:{Fernet.generate_key().decode()}"
    credentials = PostgresPosCredentialRepository(banco_limpo, CredentialCipher(server_key))
    credentials.save(T1, PosCredentials(ACCESS_KEY, SECRET_KEY), saved_by="ana", saved_at=NOW)
    credentials.save(T2, PosCredentials(WRONG_KEY, WRONG_KEY), saved_by="bia", saved_at=NOW)
    links = PostgresShopLinkRepository(banco_limpo)
    for tenant, unit, name in ((T1, U1, "loja-1"), (T1, U2, "loja-2"), (T2, U3, "loja-1")):
        links.save(tenant, ShopLink(unit, name, name, "ana", NOW))
    state = EyemobileState(
        shops=[shop("loja-1", "Centro"), shop("loja-2", "Praia")],
        sales=[
            sale("v1", f"{DAY}T15:00:00.000Z", item("1", "Café", "2", 20), shop_id="loja-1"),
            sale("v2", f"{DAY}T16:00:00.000Z", item("1", "Café", "1", 10), shop_id="loja-1"),
            sale("v3", f"{DAY}T16:00:00.000Z", item("2", "Pão", "1", 5), shop_id="loja-2"),
        ],
    )
    with eyemobile_server(state):
        production.setenv("EYEMOBILE_BASE_URL", state.base_url)
        production.setenv("POS_CREDENTIAL_KEYS", server_key)
        yield state


def _amount(engine: Engine, tenant: TenantId, unit: UnitId, day: date = DAY) -> Decimal | None:
    sales = PostgresSalesDayRepository(engine).find_day(tenant, unit, day)
    return sales.amount if sales else None


def _count(engine: Engine, table: str) -> int:
    with engine.connect() as connection:
        return int(connection.scalar(text(f"SELECT count(*) FROM {table}")) or 0)


@pytest.mark.usefixtures("eyemobile")
def test_a_venda_de_todas_as_unidades_e_a_que_falha_nao_impede_as_outras(
    banco_limpo: Engine, capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        assert cli.main(["sync-sales"]) == cli.SOME_FAILED

    output = capsys.readouterr().out
    assert [line for line in output.splitlines() if line.startswith(("ok", "FALHA", "Resumo"))] == [
        "ok restaurante t1, unidade u1: 7 dia(s) gravado(s), 0 mantido(s) do arquivo",
        "ok restaurante t1, unidade u2: 7 dia(s) gravado(s), 0 mantido(s) do arquivo",
        "FALHA restaurante t2, unidade u3: SalesFeedCredentialsRefusedError: "
        "o Eyemobile recusou as chaves; confira-as com o suporte deles",
        "Resumo: 2 ok, 1 com falha.",
    ]
    assert [_amount(banco_limpo, T1, unit) for unit in (U1, U2)] == [Decimal(30), Decimal(5)]
    assert _amount(banco_limpo, T2, U3) is None
    stored = PostgresSalesDayRepository(banco_limpo).find_day(T1, U1, DAY)
    assert stored is not None
    assert (stored.source, stored.imported_by) == (SalesSource.SYNC, None)
    for secret in (ACCESS_KEY, SECRET_KEY, WRONG_KEY, *CUSTOMER_MARKS):
        assert secret not in output
        assert secret not in caplog.text


@pytest.mark.usefixtures("eyemobile")
def test_dois_comandos_de_venda_ao_mesmo_tempo_e_mais_um_nao_duplicam(banco_limpo: Engine) -> None:
    with ThreadPoolExecutor(2) as pool:
        codes = list(pool.map(cli.main, [["sync-sales"]] * 2))
    codes.append(cli.main(["sync-sales"]))

    assert codes == [cli.SOME_FAILED] * 3
    assert [_amount(banco_limpo, T1, unit) for unit in (U1, U2)] == [Decimal(30), Decimal(5)]
    assert (_count(banco_limpo, "sales_days"), _count(banco_limpo, "sales_day_products")) == (14, 2)


# --- o ponto --------------------------------------------------------------------------------


@pytest.fixture
def rhid(production: pytest.MonkeyPatch) -> Iterator[RhidState]:
    """Um relógio de um restaurante que não existe, e depois o da unidade `u1`."""
    state = RhidState(
        lines=[
            afd.punch3(1, f"{DAY}T10:00", afd.CPF_ANA),
            afd.punch3(2, f"{DAY}T18:00", afd.CPF_ANA),
            afd.punch3(3, f"{DAY}T10:00", afd.CPF_BRUNO),
        ],
        devices=[{"id": EQUIPMENT_ID, "lastSyncDate": f"{DAY}T23:00:00-03:00"}],
    )
    clock = {"name": "Entrada", "email": EMAIL, "password": PASSWORD, "equipment_id": EQUIPMENT_ID}
    sources = [
        {"tenant_id": "t9", "unit_id": "u9", "source_id": "clock-9", **clock},
        {"tenant_id": T1, "unit_id": U1, "source_id": "clock-1", **clock},
    ]
    production.setenv("TIMECLOCK_SOURCES", json.dumps(sources))
    production.setenv("TIMECLOCK_PERSON_KEY", "k" * 32)
    with rhid_server(state):

        def local_client(*, timeout_seconds: float, attempts: int) -> RhidClient:
            return RhidClient(
                base_url=state.base_url, timeout_seconds=timeout_seconds, attempts=attempts
            )

        production.setattr(timeclock_composition, "RhidClient", local_client)
        yield state


@pytest.mark.usefixtures("rhid")
def test_o_ponto_de_todos_os_relogios_e_o_que_falha_nao_impede_o_outro(
    banco_limpo: Engine, capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        assert cli.main(["sync-timeclock"]) == cli.SOME_FAILED

    output = capsys.readouterr().out
    refused, done, summary = [
        line for line in output.splitlines() if line.startswith(("ok", "FALHA", "Resumo"))
    ]
    assert refused.startswith(
        "FALHA restaurante t9, unidade u9, relógio clock-9: RestaurantNotFoundError"
    )
    assert done == (
        "ok restaurante t1, unidade u1, relógio clock-1: 3 marcação(ões) nova(s), "
        "0 divergente(s), 0 linha(s) com problema"
    )
    assert summary == "Resumo: 1 ok, 1 com falha."
    assert _count(banco_limpo, "time_records") == 3  # noqa: PLR2004
    numbers = {cpf.lstrip("0") for cpf in (afd.CPF_ANA, afd.CPF_BRUNO)}
    for secret in (*numbers, EMAIL, PASSWORD, TOKEN):
        assert secret not in output
        assert secret not in caplog.text


@pytest.mark.usefixtures("rhid")
def test_dois_comandos_de_ponto_ao_mesmo_tempo_e_mais_um_nao_duplicam(banco_limpo: Engine) -> None:
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(cli.main, [["sync-timeclock"]] * 2))
    cli.main(["sync-timeclock"])

    assert _count(banco_limpo, "time_records") == 3  # noqa: PLR2004
