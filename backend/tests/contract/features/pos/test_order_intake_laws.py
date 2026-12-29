"""As leis L-OI1 a L-OI3, contra o fake e o adapter do Eyemobile em loopback (sem banco).

L-OI4 e a tradução de cada status são do adapter: `test_eyemobile_order_intake.py`.
"""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_client import EyemobileClient
from restaurant_hub.features.pos.adapters.out.eyemobile.eyemobile_order_intake import (
    EyemobileOrderIntake,
)
from restaurant_hub.features.pos.application.ports.out.order_intake import (
    IntakeAnswer,
    IntakeOutcome,
    IntakeProblem,
    OrderIntake,
    PosOrder,
    PosOrderLine,
)
from restaurant_hub.features.pos.domain.value_objects.pos_credentials import PosCredentials
from tests.fakes.features.pos import eyemobile_server as eye
from tests.fakes.features.pos.eyemobile_order_server import open_state, order_server
from tests.fakes.features.pos.in_memory_order_intake import InMemoryOrderIntake
from tests.fakes.shared.fake_clock import FakeClock

pytestmark = pytest.mark.contract

KEYS = PosCredentials(eye.ACCESS_KEY, eye.SECRET_KEY)
ORDER = PosOrder("o1", "Mesa 12", (PosOrderLine("10", Decimal("89.90"), 2),))


@dataclass(frozen=True)
class IntakeWorld:
    """O PDV no ar, o mesmo fora do ar, o que perde a resposta, e quantos pedidos entraram."""

    intake: OrderIntake
    down: OrderIntake
    losing: OrderIntake
    received: Callable[[], int]


@pytest.fixture(params=("fake", "eyemobile"))
def world(request: pytest.FixtureRequest) -> Iterator[IntakeWorld]:
    if request.param == "fake":
        intake = InMemoryOrderIntake(KEYS)
        yield IntakeWorld(
            intake,
            InMemoryOrderIntake(
                KEYS, IntakeAnswer(IntakeOutcome.NOT_SENT, problem=IntakeProblem.UNAVAILABLE)
            ),
            InMemoryOrderIntake(
                KEYS, IntakeAnswer(IntakeOutcome.UNKNOWN, problem=IntakeProblem.ANSWER_LOST)
            ),
            lambda: len(intake.received),
        )
        return
    clock = FakeClock(datetime(2026, 12, 29, 20, tzinfo=UTC))

    def _intake(base_url: str) -> EyemobileOrderIntake:
        return EyemobileOrderIntake(
            EyemobileClient(base_url=base_url, timeout_seconds=5, attempts=1), clock
        )

    losing = open_state()
    losing.order_answers = [None]
    with order_server(open_state()) as state, order_server(losing):
        yield IntakeWorld(
            _intake(state.base_url),
            _intake("http://127.0.0.1:1/v1"),
            _intake(losing.base_url),
            lambda: len(state.orders),
        )


def test_l_oi1_o_aceito_traz_o_id_do_pdv(world: IntakeWorld) -> None:
    answer = world.intake.send(KEYS, "loja-1", ORDER)

    assert (answer.outcome, answer.problem) == (IntakeOutcome.ACCEPTED, None)
    assert answer.pos_order_id


def test_l_oi1_a_falha_volta_na_resposta(world: IntakeWorld) -> None:
    refused = world.intake.send(PosCredentials("outra", "chave"), "loja-1", ORDER)

    assert refused == IntakeAnswer(IntakeOutcome.NOT_SENT, problem=IntakeProblem.KEYS_REFUSED)
    assert world.received() == 0


def test_l_oi2_fora_do_ar_nao_saiu_e_a_resposta_perdida_e_duvida(world: IntakeWorld) -> None:
    down, lost = (intake.send(KEYS, "loja-1", ORDER) for intake in (world.down, world.losing))

    assert down == IntakeAnswer(IntakeOutcome.NOT_SENT, problem=IntakeProblem.UNAVAILABLE)
    assert lost == IntakeAnswer(IntakeOutcome.UNKNOWN, problem=IntakeProblem.ANSWER_LOST)


def test_l_oi3_cada_chamada_e_uma_entrega(world: IntakeWorld) -> None:
    ids = {world.intake.send(KEYS, "loja-1", ORDER).pos_order_id for _ in range(2)}

    assert world.received() == len(ids) == 2  # noqa: PLR2004 — as duas chamadas
