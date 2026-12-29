"""O trabalho de `send-table-orders`: uma parte por unidade, com o ator do restaurante dela."""

import pytest

from restaurant_hub.features.ordering.adapters.inbound.cli.send_orders_job import (
    SendTableOrdersJob,
)
from restaurant_hub.features.ordering.application.ports.out.till import TillAnswer, TillOutcome
from restaurant_hub.features.ordering.domain.value_objects.till import TillProblem
from tests.unit.features.ordering.application.support import World

pytestmark = pytest.mark.unit


def _job(world: World, issued: list[str]) -> SendTableOrdersJob:
    def _issue(tenant_id: str) -> object:
        issued.append(tenant_id)
        return world.actor

    use_cases = world.use_cases()
    return SendTableOrdersJob(
        use_cases["list_due_till_units"], use_cases["send_due_orders"], _issue
    )


def test_uma_parte_por_unidade_com_pedido_na_hora() -> None:
    world = World()
    issued: list[str] = []
    assert list(_job(world, issued).parts()) == []
    world.to_till()

    done = [(name, work()) for name, work in _job(world, issued).parts()]

    assert done == [
        (
            "restaurante t1, unidade u1",
            "1 pedido(s) no caixa, 0 esperando, 0 para a equipe ver",
        )
    ]
    assert issued == ["t1"]


def test_o_pdv_fora_do_ar_nao_e_falha_do_comando() -> None:
    world = World()
    world.to_till()
    world.till.answers = [TillAnswer(TillOutcome.NOT_SENT, problem=TillProblem.UNAVAILABLE)]

    ((_, work),) = _job(world, []).parts()

    assert work() == "0 pedido(s) no caixa, 1 esperando, 0 para a equipe ver"
