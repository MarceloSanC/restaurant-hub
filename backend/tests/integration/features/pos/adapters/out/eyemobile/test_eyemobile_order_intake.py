"""`EyemobileOrderIntake` contra o servidor falso em loopback (Stage 11.5).

As leis do port estão em `tests/contract/features/pos/test_order_intake_laws.py`; aqui fica o que é
do Eyemobile: o corpo do pedido, o evento da loja, cada status e a resposta que se perde. Não usa
banco nem rede externa.
"""

import json
import logging
import socket
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest

from restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_client import EyemobileClient
from restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_order_intake import (
    EyemobileOrderIntake,
)
from restaurant_hub.features.pos.application.ports.out.order_intake import (
    IntakeAnswer,
    IntakeOutcome,
    IntakeProblem,
    PosOrder,
    PosOrderLine,
)
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials
from tests.fakes.features.pos import eyemobile_server as eye
from tests.fakes.features.pos.eyemobile_order_server import (
    OrderState,
    event,
    open_state,
    order_server,
)
from tests.fakes.shared.fake_clock import FakeClock

pytestmark = pytest.mark.integration

_KEYS = PosCredentials(eye.ACCESS_KEY, eye.SECRET_KEY)
_NOW = datetime(2026, 12, 29, 20, tzinfo=UTC)
_ORDER = PosOrder(
    "o1",
    "Mesa 12",
    (PosOrderLine("10", Decimal("89.90"), 2), PosOrderLine("7", Decimal("7.50"), 1)),
)
_UNKNOWN = IntakeAnswer(IntakeOutcome.UNKNOWN, problem=IntakeProblem.ANSWER_LOST)
_NO_EVENT = IntakeAnswer(IntakeOutcome.NOT_SENT, problem=IntakeProblem.NO_OPEN_EVENT)


@pytest.fixture
def pdv() -> Iterator[OrderState]:
    with order_server(open_state()) as state:
        yield state


def _send(state: OrderState, *, timeout: float = 5, keys: PosCredentials = _KEYS) -> IntakeAnswer:
    client = EyemobileClient(base_url=state.base_url, timeout_seconds=timeout, sleep=lambda _: None)
    return EyemobileOrderIntake(client, FakeClock(_NOW)).send(keys, "loja-1", _ORDER)


def test_o_corpo_e_o_da_especificacao_sem_nada_do_cliente(pdv: OrderState) -> None:
    assert _send(pdv) == IntakeAnswer(IntakeOutcome.ACCEPTED, pos_order_id="pedido-1")

    assert pdv.orders == [
        {
            "event_id": "ev-1",
            "point_id": "loja-1",
            "delivery_type": 0,
            "reference_key": "o1",
            "comment": "Mesa 12",
            "order_items": [
                {"product_id": "10", "price": 89.9, "quantity": 2, "measure": 1},
                {"product_id": "7", "price": 7.5, "quantity": 1, "measure": 1},
            ],
        }
    ]


@pytest.mark.parametrize(
    "other",
    [
        event("ev-2", status=5),
        event("ev-2", status=1),
        event("ev-2", start="2026-12-31T00:00:00.000Z"),
        event("ev-2", end="2026-12-28T19:59:59.000Z"),
        event("ev-2", end="sem data"),
        event("ev-2", start="sem data"),
    ],
)
def test_vale_o_unico_evento_aberto_da_loja(pdv: OrderState, other: dict[str, Any]) -> None:
    pdv.events.insert(0, other)
    pdv.event_shops["ev-2"] = {"loja-1"}

    _send(pdv)
    assert [order["event_id"] for order in pdv.orders] == ["ev-1"]

    pdv.events.pop()  # só o que não vale
    assert _send(pdv) == _NO_EVENT


def test_evento_sem_fim_ou_sem_fuso_vale_e_o_de_outra_loja_nao_conta(pdv: OrderState) -> None:
    pdv.events = [event("ev-1", start="2026-01-01T00:00:00", end=None), event("ev-2")]
    pdv.event_shops["ev-2"] = {"loja-2"}

    assert _send(pdv).outcome is IntakeOutcome.ACCEPTED


@pytest.mark.parametrize(
    "opened",
    [
        event("ev-1", end="2026-12-29T00:00:00.000Z"),  # só a data: vale até o fim do dia
        event("ev-1", end="2026-12-29T18:00:00"),  # sem fuso: 18h de Brasília ainda não passou
        event("ev-1", start="2026-12-29T21:00:00.000Z"),
    ],
)
def test_o_periodo_tem_um_dia_de_folga(pdv: OrderState, opened: dict[str, Any]) -> None:
    pdv.events = [opened]

    assert _send(pdv).outcome is IntakeOutcome.ACCEPTED


def test_dois_eventos_da_loja_nao_se_adivinha(pdv: OrderState) -> None:
    pdv.events.append(event("ev-2"))
    pdv.event_shops["ev-2"] = {"loja-1"}

    assert _send(pdv) == _NO_EVENT
    assert pdv.posts == 0


@pytest.mark.parametrize(
    ("status", "problem"),
    [
        (401, IntakeProblem.KEYS_REFUSED),
        (429, IntakeProblem.BUSY),
        (500, IntakeProblem.UNAVAILABLE),
    ],
)
def test_a_falha_ao_ler_os_eventos_nao_deixa_o_pedido_sair(
    pdv: OrderState, status: int, problem: IntakeProblem
) -> None:
    pdv.scripted["/events"] = [eye.ScriptedAnswer(status) for _ in range(9)]

    assert _send(pdv) == IntakeAnswer(IntakeOutcome.NOT_SENT, problem=problem)
    assert pdv.posts == 0


@pytest.mark.parametrize(
    ("status", "outcome", "problem"),
    [
        (400, IntakeOutcome.REFUSED, IntakeProblem.REFUSED),
        (404, IntakeOutcome.REFUSED, IntakeProblem.REFUSED),
        (422, IntakeOutcome.REFUSED, IntakeProblem.REFUSED),
        (401, IntakeOutcome.NOT_SENT, IntakeProblem.KEYS_REFUSED),
        (403, IntakeOutcome.NOT_SENT, IntakeProblem.KEYS_REFUSED),
        (429, IntakeOutcome.NOT_SENT, IntakeProblem.BUSY),
        *(
            (status, IntakeOutcome.UNKNOWN, IntakeProblem.ANSWER_LOST)
            for status in (201, 204, 302, 408, 409, 500, 502, 503, 504)
        ),
    ],
)
def test_cada_status_do_pedido_e_uma_tentativa_so(
    pdv: OrderState, status: int, outcome: IntakeOutcome, problem: IntakeProblem
) -> None:
    pdv.order_answers = [eye.ScriptedAnswer(status, headers={"Location": "/v1/orders"})]

    assert _send(pdv) == IntakeAnswer(outcome, problem=problem)
    assert pdv.posts == 1


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"<html>",
        b"[]",
        b"{}",
        b'{"order": null}',
        b'{"order": {}}',
        b'{"order": {"id": ""}}',
        b'{"order": {"id": "a\\nb"}}',
        b'{"order": {"id": true}}',
        pytest.param(b"[" * 100_000, id="aninhado"),
        pytest.param(b" " * (1024 * 1024 + 1), id="grande"),
    ],
)
def test_o_200_que_nao_se_entende_e_duvida(pdv: OrderState, body: bytes) -> None:
    pdv.order_answers = [eye.ScriptedAnswer(200, body)]

    assert _send(pdv) == _UNKNOWN


def test_o_id_numerico_tambem_serve(pdv: OrderState) -> None:
    pdv.order_answers = [eye.ScriptedAnswer(200, json.dumps({"order": {"id": 77}}).encode())]

    assert _send(pdv).pos_order_id == "77"


def test_a_conexao_que_cai_depois_de_o_pedido_entrar_e_duvida(pdv: OrderState) -> None:
    pdv.order_answers = [None]

    assert _send(pdv) == _UNKNOWN
    assert (len(pdv.orders), pdv.posts) == (1, 1)


@pytest.mark.parametrize("headers", [{}, {"Content-Length": "9999"}])
def test_a_resposta_que_nao_termina_e_duvida(pdv: OrderState, headers: dict[str, str]) -> None:
    """Um byte por vez passa do prazo; e o corpo mais curto que o anunciado não se lê."""
    pace = 0.0 if headers else 0.1
    body = b'{"order": {"id": "x"}' if headers else b'{"order": {"id": "x"}}'
    pdv.order_answers = [eye.ScriptedAnswer(200, body, headers, pace)]

    assert _send(pdv, timeout=0.5) == _UNKNOWN


def test_sem_conexao_na_hora_do_pedido_nada_saiu(
    pdv: OrderState, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _refuse(*_: object, **__: object) -> socket.socket:
        raise ConnectionRefusedError

    client = EyemobileClient(base_url=pdv.base_url, sleep=lambda _: None)
    intake = EyemobileOrderIntake(client, FakeClock(_NOW))
    monkeypatch.setattr(intake, "_open_event", lambda *_: "ev-1")
    monkeypatch.setattr(socket, "create_connection", _refuse)

    answer = intake.send(_KEYS, "loja-1", _ORDER)

    assert answer == IntakeAnswer(IntakeOutcome.NOT_SENT, problem=IntakeProblem.UNAVAILABLE)


def test_l_oi4_nem_chave_nem_corpo_nem_cliente_no_log(
    pdv: OrderState, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        answers = [_send(pdv)]
        for scripted in (eye.ScriptedAnswer(500, b"Fulana de Tal"), None):
            pdv.order_answers = [scripted]
            answers.append(_send(pdv))

    seen = caplog.text + repr(answers)
    for mark in (*eye.CUSTOMER_MARKS, eye.ACCESS_KEY, eye.SECRET_KEY, "Mesa 12", "127.0.0.1"):
        assert mark not in seen
    assert "status 500" in seen
