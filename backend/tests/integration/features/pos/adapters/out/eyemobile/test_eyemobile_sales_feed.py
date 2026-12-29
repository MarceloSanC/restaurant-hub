"""`EyemobileSalesFeed` contra o servidor falso em loopback (Stage 10.2).

As leis do port estão em `tests/contract/features/pos/test_sales_feed_laws.py`; aqui fica o que é do
Eyemobile: páginas, repetição, limite de requisições, respostas fora da forma, segredo e dado do
cliente. Não usa banco nem rede externa.
"""

import json
import logging
import traceback
from collections.abc import Iterator
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_client import (
    EYEMOBILE_BASE_URL,
    EyemobileClient,
)
from restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_sales_feed import (
    EyemobileSalesFeed,
)
from restaurant_hub.features.pos.application.errors import (
    SalesFeedBusyError,
    SalesFeedCredentialsRefusedError,
    SalesFeedError,
    SalesFeedUnavailableError,
    SalesFeedUnexpectedAnswerError,
)
from restaurant_hub.features.pos.application.ports.out.sales_feed import FeedSales, FeedShop
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials
from restaurant_hub.features.pos.domain.value_objects.sold_product import SoldProduct
from tests.contract.features.pos.support import D1, D2, sold
from tests.fakes.features.pos import eyemobile_server as eye

pytestmark = pytest.mark.integration

_KEYS = PosCredentials(eye.ACCESS_KEY, eye.SECRET_KEY)
_ZONE = ZoneInfo("America/Sao_Paulo")
_NOON = "2026-12-01T12:00:00-03:00"


@pytest.fixture
def pdv() -> Iterator[eye.EyemobileState]:
    with eye.eyemobile_server(eye.EyemobileState(shops=[eye.shop("loja-1", "Matriz")])) as state:
        yield state


def _feed(
    state: eye.EyemobileState,
    sleeps: list[float] | None = None,
    *,
    operation_seconds: float = 30,
    max_body_bytes: int = 1_000_000,
) -> EyemobileSalesFeed:
    return EyemobileSalesFeed(
        EyemobileClient(
            base_url=state.base_url,
            operation_seconds=operation_seconds,
            max_body_bytes=max_body_bytes,
            sleep=(sleeps if sleeps is not None else []).append,
        )
    )


def _read(
    state: eye.EyemobileState,
    sleeps: list[float] | None = None,
    *,
    operation_seconds: float = 30,
    max_body_bytes: int = 1_000_000,
) -> FeedSales:
    feed = _feed(state, sleeps, operation_seconds=operation_seconds, max_body_bytes=max_body_bytes)
    return feed.read_sales(_KEYS, "loja-1", D1, D1, _ZONE)


def _sold_on_d1(state: eye.EyemobileState) -> tuple[SoldProduct, ...]:
    return _read(state).days[0].products


def test_todas_as_paginas_e_a_venda_repetida_conta_uma_vez(pdv: eye.EyemobileState) -> None:
    pdv.sales = [eye.sale(f"v{n}", _NOON, eye.item("1", "Pão", 1, 0.1)) for n in range(230)]
    pdv.sales.insert(150, pdv.sales[99])

    assert _sold_on_d1(pdv) == (sold("1", "230", "23", "Pão"),)
    pages = [query for path, query in pdv.requests if path == "/transactions"]
    assert [(q["limit"], q["offset"]) for q in pages] == [
        ("100", "0"),
        ("100", "100"),
        ("100", "200"),
    ]
    # Dia 1 em São Paulo, com um dia de folga antes e dois depois do início do último.
    assert {(q["point_id"], q["start"], q["end"]) for q in pages} == {
        ("loja-1", "2026-11-30T03:00:00Z", "2026-12-03T03:00:00Z")
    }


def test_nada_do_cliente_final_passa(
    pdv: eye.EyemobileState, caplog: pytest.LogCaptureFixture
) -> None:
    pdv.sales = [eye.sale("v1", _NOON, eye.item("1", "Pão", 1, 5), total=9)]
    with caplog.at_level(logging.DEBUG):
        sales = _read(pdv)
    broken = eye.sale("v2", _NOON, eye.item("1", "Pão", "muito", 5), total=5)
    pdv.sales.append(broken)
    with pytest.raises(SalesFeedUnexpectedAnswerError) as excinfo:
        _read(pdv)

    seen = repr(sales) + caplog.text + "".join(traceback.format_exception(excinfo.value))
    for mark in (*eye.CUSTOMER_MARKS, eye.ACCESS_KEY, eye.SECRET_KEY):
        assert mark not in seen
    assert "1 vendas com itens que não somam o total" in caplog.text


@pytest.mark.parametrize(
    ("kind", "counted"), [(0, True), (15, True), (18, True), (4, False), (1, False), (17, False)]
)
def test_so_os_tipos_de_venda_contam(pdv: eye.EyemobileState, kind: int, counted: bool) -> None:
    pdv.sales = [eye.sale("v1", _NOON, eye.item("1", "Pão", 1, 5), kind=kind)]

    assert _sold_on_d1(pdv) == ((sold("1", "1", "5", "Pão"),) if counted else ())


def test_devolucao_e_venda_que_nao_fecha_sao_contadas_e_nao_escondidas(
    pdv: eye.EyemobileState,
) -> None:
    pdv.sales = [
        eye.sale("v1", _NOON, eye.item("1", "Pão", 1, 10), total=11),
        eye.sale("v2", _NOON, eye.item("1", "Pão", 1, 10), total=10.004),
        eye.sale("v3", _NOON, eye.item("1", "Pão", 1, 10), kind=3),
        eye.sale("v4", "2026-12-02T12:00:00-03:00", eye.item("1", "Pão", 1, 10), kind=3),
        eye.sale("v5", _NOON, eye.item("1", "Pão", 1, 10), kind=3, cancelled=True),
        eye.sale("v6", _NOON, total=7),
    ]

    sales = _read(pdv)

    assert sales.days[0].products == (sold("1", "2", "20", "Pão"),)
    assert (sales.refund_count, sales.unmatched_sale_count) == (1, 2)


@pytest.mark.parametrize(
    ("shift", "belongs"),
    [
        ("2026-12-01", True),
        ("2026-12-01T00:00:00Z", True),
        ("2026-12-01T00:00:00-03:00", True),
        # Instante: 22h30 do dia 1 em São Paulo já é dia 2 em UTC.
        ("2026-12-02T01:30:00.000Z", True),
        ("2026-12-01T02:00:00Z", False),
        ("2026-12-01T08:00:00", True),
        ("2026-12-02T00:00:00.000Z", False),
    ],
)
def test_as_formas_do_dia_do_turno(pdv: eye.EyemobileState, shift: str, belongs: bool) -> None:
    pdv.sales = [eye.sale("v1", _NOON, eye.item("1", "Pão", 1, 5), shift=shift)]

    assert bool(_sold_on_d1(pdv)) is belongs


def test_numero_em_texto_ruido_de_ponto_flutuante_e_nome_torto(pdv: eye.EyemobileState) -> None:
    long_name = "  Filé\t à\n parmegiana " + "x" * 200
    pdv.sales = [
        eye.sale("v1", _NOON, eye.item(205, long_name, "0.1000000001", 0.1)),
        eye.sale("v2", _NOON, eye.item(205, "Filé", 0.2, 0.2)),
        eye.sale("v3", _NOON, eye.item(7, "", 0.30000000000000004, 1.005)),
        eye.sale("v4", _NOON, eye.item(8, "Brinde anulado", 0, 0)),
    ]

    # O item sem nome cai no nome do produto, que aqui também é vazio, e daí no código.
    first, second = _sold_on_d1(pdv)
    assert (first.code.value, first.quantity.value, first.amount.value) == (
        "205",
        Decimal("0.300"),
        Decimal("0.30"),
    )
    assert first.name.value == ("Filé à parmegiana " + "x" * 200)[:120]
    assert second == sold("7", "0.3", "1.01", "7")


@pytest.mark.parametrize(
    "change",
    [
        {"cancelled": None},
        {"type": "0"},
        {"id": None},
        {"point": None},
        {"shift": None},
        {"shift": {"date": None}},
        {"shift": {"date": "ontem"}},
        {"transaction_items": None},
        {"transaction_items": ["x"]},
        {"transaction_items": [{**eye.item("1", "Pão", 1, 5), "product": None}]},
        {"transaction_items": [eye.item(None, "Pão", 1, 5)]},
        {"transaction_items": [eye.item("1", "Pão", None, 5)]},
        {"transaction_items": [eye.item("1", "Pão", True, 5)]},
        {"transaction_items": [eye.item("1", "Pão", 1, -5)]},
        {"transaction_items": [eye.item("1", "Pão", 1, 10**13)]},
        {"transaction_items": [eye.item("9", "Pão", 0, 5)]},
        {"transaction_items": [eye.item("x" * 61, "Pão", 1, 5)]},
        {"total": "cinco"},
    ],
)
def test_venda_fora_da_forma_falha_a_leitura_inteira(
    pdv: eye.EyemobileState, change: dict[str, Any]
) -> None:
    good = eye.sale("v1", _NOON, eye.item("1", "Pão", 1, 5))
    pdv.sales = [good]
    page = {"has_more": False, "data": [good, {**good, "id": "v2", **change}]}
    pdv.scripted["/transactions"] = [eye.ScriptedAnswer(200, json.dumps(page).encode())]

    with pytest.raises(SalesFeedUnexpectedAnswerError):
        _read(pdv)


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"<html>",
        b"[]",
        b"{}",
        b'{"data": {}, "has_more": false}',
        b'{"data": [1], "has_more": false}',
        b'{"data": []}',
        b'{"data": [], "has_more": true}',
        b'{"data": [], "has_more": false, "x": NaN}',
        b"[" * 100_000,
    ],
    ids=range(10),
)
def test_corpo_fora_da_forma(pdv: eye.EyemobileState, body: bytes) -> None:
    pdv.scripted["/transactions"] = [eye.ScriptedAnswer(200, body)]

    with pytest.raises(SalesFeedUnexpectedAnswerError):
        _read(pdv)


def test_colecao_sem_fim_e_corpo_grande_demais_param(
    pdv: eye.EyemobileState, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_client.MAX_PAGES", 2
    )
    pdv.sales = [eye.sale(f"v{n}", _NOON, eye.item("1", "Pão", 1, 1)) for n in range(201)]

    with pytest.raises(SalesFeedUnexpectedAnswerError, match="sem fim"):
        _read(pdv)
    with pytest.raises(SalesFeedUnexpectedAnswerError, match="limite"):
        _read(pdv, max_body_bytes=1000)


def test_a_falha_passageira_se_repete_e_a_segunda_pagina_que_cai_nao_entrega_parte(
    pdv: eye.EyemobileState,
) -> None:
    pdv.sales = [eye.sale("v1", _NOON, eye.item("1", "Pão", 1, 5))]
    sleeps: list[float] = []
    pdv.scripted["/transactions"] = [eye.ScriptedAnswer(500), eye.ScriptedAnswer(408)]
    assert _read(pdv, sleeps=sleeps).days[0].products == (sold("1", "1", "5", "Pão"),)
    assert sleeps == [1.0, 2.0]

    first = {"has_more": True, "data": [{**pdv.sales[0], "id": f"p{n}"} for n in range(100)]}
    pdv.scripted["/transactions"] = [
        eye.ScriptedAnswer(200, json.dumps(first).encode()),
        *[eye.ScriptedAnswer(502)] * 3,
    ]
    with pytest.raises(SalesFeedUnavailableError, match="status 502"):
        _read(pdv)


@pytest.mark.parametrize(
    ("header", "waits"),
    [
        ({"Retry-After": "3"}, [3.0, 3.0]),
        ({"Retry-After": "Wed, 21 Oct"}, [1.0, 2.0]),
        ({}, [1, 2]),
    ],
)
def test_o_limite_de_requisicoes_espera_o_que_o_pdv_pede(
    pdv: eye.EyemobileState, header: dict[str, str], waits: list[float]
) -> None:
    sleeps: list[float] = []
    pdv.scripted["/transactions"] = [eye.ScriptedAnswer(429, headers=header)] * 2
    _read(pdv, sleeps=sleeps)
    assert sleeps == waits

    pdv.scripted["/transactions"] = [eye.ScriptedAnswer(429, headers=header)] * 3
    with pytest.raises(SalesFeedBusyError):
        _read(pdv)


def test_espera_longa_demais_nao_segura_a_requisicao(pdv: eye.EyemobileState) -> None:
    sleeps: list[float] = []
    pdv.scripted["/points/loja-1"] = [eye.ScriptedAnswer(429, headers={"Retry-After": "60"})]

    with pytest.raises(SalesFeedBusyError):
        _read(pdv, sleeps=sleeps)
    assert (sleeps, pdv.paths()) == ([], ["/points/loja-1"])


def test_o_prazo_e_da_operacao_inteira(pdv: eye.EyemobileState) -> None:
    slow = eye.ScriptedAnswer(200, b" " * 100, seconds_per_byte=0.02)
    pdv.scripted["/points/loja-1"] = [slow]
    with pytest.raises(SalesFeedUnavailableError):
        _read(pdv, operation_seconds=0.3)

    with pytest.raises(SalesFeedUnavailableError, match="tempo da operação"):
        _read(pdv, operation_seconds=0)


@pytest.mark.parametrize("status", [401, 403])
def test_chave_recusada_nao_se_repete(pdv: eye.EyemobileState, status: int) -> None:
    pdv.scripted["/points/loja-1"] = [eye.ScriptedAnswer(status, eye.SECRET_KEY.encode())]

    with pytest.raises(SalesFeedCredentialsRefusedError):
        _read(pdv)
    assert pdv.paths() == ["/points/loja-1"]


def test_redirecionamento_nao_leva_as_chaves_a_outro_endereco(pdv: eye.EyemobileState) -> None:
    with eye.eyemobile_server(eye.EyemobileState()) as other:
        away = eye.ScriptedAnswer(302, headers={"Location": f"{other.base_url}/points"})
        pdv.scripted["/points"] = [away]
        with pytest.raises(SalesFeedUnexpectedAnswerError, match="302"):
            _feed(pdv).list_shops(_KEYS)
        assert other.requests == []


def test_servidor_ausente_e_erro_do_port_sem_a_excecao_original() -> None:
    client = EyemobileClient(base_url="http://127.0.0.1:9", sleep=lambda _: None)

    with pytest.raises(SalesFeedError) as excinfo:
        EyemobileSalesFeed(client).list_shops(_KEYS)

    assert isinstance(excinfo.value, SalesFeedUnavailableError)
    assert eye.SECRET_KEY not in "".join(traceback.format_exception(excinfo.value))


def test_o_nome_de_exibicao_da_loja_e_o_id_escapado(pdv: eye.EyemobileState) -> None:
    pdv.shops = [eye.shop("a/b?c", "Interno", label=" Loja do Centro ")]

    assert _feed(pdv).list_shops(_KEYS) == (FeedShop("a/b?c", "Loja do Centro", True),)
    pdv.scripted["/points/a%2Fb%3Fc"] = [eye.ScriptedAnswer(200, b"{}")]
    days = _feed(pdv).read_sales(_KEYS, "a/b?c", D1, D2, _ZONE).days
    assert [day.products for day in days] == [(), ()]


def test_so_https_fora_do_loopback_e_ao_menos_uma_tentativa() -> None:
    assert EyemobileClient().base_url == EYEMOBILE_BASE_URL
    for url in ("http://api.eyemobile.com.br/v1", "ftp://127.0.0.1", "api.eyemobile.com.br"):
        with pytest.raises(ValueError, match="https"):
            EyemobileClient(base_url=url)
    with pytest.raises(ValueError, match="tentativa"):
        EyemobileClient(attempts=0)
