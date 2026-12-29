"""A fachada que envia pedido ao PDV: quando a unidade está ligada, e a falha que volta."""

from decimal import Decimal

import pytest

from restaurant_hub.features.pos.application.errors import (
    CredentialEncryptionNotConfiguredError,
    CredentialUnreadableError,
)
from restaurant_hub.features.pos.application.facade import (
    IntakeAnswer,
    IntakeOutcome,
    IntakeProblem,
    PosOrder,
    PosOrderFacade,
    PosOrderLine,
)
from tests.contract.features.pos.support import T1, T2, U1, U2
from tests.fakes.features.pos.in_memory_order_intake import InMemoryOrderIntake
from tests.unit.features.pos.application.support import KEYS, World

pytestmark = pytest.mark.unit

_ORDER = PosOrder("o1", "Mesa 12", (PosOrderLine("10", Decimal("89.90"), 2),))
_NOT_CONNECTED = IntakeAnswer(IntakeOutcome.NOT_SENT, problem=IntakeProblem.NOT_CONNECTED)


@pytest.fixture
def world() -> World:
    return World()


@pytest.fixture
def intake() -> InMemoryOrderIntake:
    return InMemoryOrderIntake(KEYS)


def _facade(world: World, intake: InMemoryOrderIntake, *, enabled: bool = True) -> PosOrderFacade:
    return PosOrderFacade(world.credentials, world.links, intake, enabled=enabled)


def test_recebe_pedido_a_unidade_com_chave_loja_e_envio_ligado(
    world: World, intake: InMemoryOrderIntake
) -> None:
    facade = _facade(world, intake)

    assert facade.takes_orders(T1, U1)
    assert not facade.takes_orders(T1, U2)
    assert not facade.takes_orders(T2, U1)
    assert not _facade(world, intake, enabled=False).takes_orders(T1, U1)
    world.credentials.delete(T1)
    assert not facade.takes_orders(T1, U1)


def test_o_pedido_vai_a_loja_da_unidade(world: World, intake: InMemoryOrderIntake) -> None:
    answer = _facade(world, intake).send_order(T1, U1, _ORDER)

    assert answer == IntakeAnswer(IntakeOutcome.ACCEPTED, pos_order_id="pdv-1")
    assert intake.received == [("loja-1", _ORDER)]


def test_a_ligacao_desfeita_depois_do_pedido_nao_envia(
    world: World, intake: InMemoryOrderIntake
) -> None:
    facade = _facade(world, intake)

    assert facade.send_order(T1, U2, _ORDER) == _NOT_CONNECTED
    world.credentials.delete(T1)
    assert facade.send_order(T1, U1, _ORDER) == _NOT_CONNECTED
    assert _facade(world, intake, enabled=False).send_order(T1, U1, _ORDER) == _NOT_CONNECTED
    assert intake.received == []


@pytest.mark.parametrize(
    "error", [CredentialUnreadableError, CredentialEncryptionNotConfiguredError]
)
def test_a_chave_que_nao_abre_e_chave_recusada(
    world: World,
    intake: InMemoryOrderIntake,
    error: type[Exception],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _fail(*_: object) -> None:
        raise error

    monkeypatch.setattr(world.credentials, "find_credentials", _fail)

    answer = _facade(world, intake).send_order(T1, U1, _ORDER)

    assert answer == IntakeAnswer(IntakeOutcome.NOT_SENT, problem=IntakeProblem.KEYS_REFUSED)
    assert intake.received == []
