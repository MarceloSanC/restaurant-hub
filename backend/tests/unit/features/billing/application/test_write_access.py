"""Se o restaurante pode gravar: a regra ligada, desligada e com a assinatura ilegível."""

import logging

import pytest

from restaurant_hub.features.billing.application.facade import BillingWriteAccessFacade
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.plan import Plan
from tests.unit.features.billing.application.support import T1, T2, World

pytestmark = pytest.mark.unit

_TOLERANCIA = 7


def _world(*, blocks_writes: bool = True) -> World:
    return World(
        plan=Plan(None, trial_days=14, overdue_grace_days=_TOLERANCIA, blocks_writes=blocks_writes)
    )


def test_sem_nada_gravado_o_restaurante_grava_para_sempre() -> None:
    world = _world()
    world.after(5000)

    assert BillingWriteAccessFacade(world.facade).accepts_writes(T1) is True


def test_em_atraso_grava_suspenso_nao_e_pago_volta_na_hora() -> None:
    world = _world()
    acesso = BillingWriteAccessFacade(world.facade)
    pago_ate = world.pay().paid_through
    assert pago_ate is not None

    world.after(30 + _TOLERANCIA)
    assert acesso.accepts_writes(T1) is True

    world.after(1)
    assert acesso.accepts_writes(T1) is False
    assert acesso.accepts_writes(T2) is True, "o vizinho não paga pela suspensão"

    world.pay(world.seen().next_period.starts_on)
    assert acesso.accepts_writes(T1) is True


def test_desligado_o_suspenso_grava() -> None:
    world = _world(blocks_writes=False)
    world.pay()
    world.after(400)

    assert world.facade.subscription_state(T1).status == "suspended"
    assert BillingWriteAccessFacade(world.facade).accepts_writes(T1) is True


def test_assinatura_ilegivel_libera_a_escrita_e_vai_para_o_log(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    world = _world()

    def quebra(tenant_id: TenantId) -> None:
        raise ConnectionError("banco fora")

    monkeypatch.setattr(world.subscriptions, "find_by_tenant", quebra)
    with caplog.at_level(logging.ERROR):
        assert BillingWriteAccessFacade(world.facade).accepts_writes(T1) is True

    (registro,) = caplog.records
    assert "restaurante=t1" in registro.getMessage()
    assert registro.exc_info is not None
