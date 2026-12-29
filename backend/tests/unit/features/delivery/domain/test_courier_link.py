"""O link do entregador: de que saída é, de quem é e até quando abre."""

import pytest

from restaurant_hub.features.delivery.domain.entities.courier_link import CourierLink
from restaurant_hub.features.delivery.domain.entities.delivery_run import DeliveryRun
from restaurant_hub.features.delivery.domain.exceptions.errors import RunAlreadyClosedError
from restaurant_hub.features.delivery.domain.value_objects.settled_by import SettledBy
from tests.unit.features.delivery.domain.support import (
    CREATED,
    ENDED,
    LEFT,
    T1,
    U1,
    courier,
    delivery,
    run,
)

pytestmark = pytest.mark.unit

_PLANNED = run("d1")
_EN_ROUTE = _PLANNED.depart(courier(), LEFT)
_FINISHED = _EN_ROUTE.record(
    delivery().include_in_run().dispatch(courier(), LEFT).complete(ENDED), SettledBy.TEAM
)
_CANCELLED = _PLANNED.cancel(ENDED)


@pytest.mark.parametrize("open_run", [_PLANNED, _EN_ROUTE])
def test_a_saida_aberta_recebe_link_do_entregador_dela(open_run: DeliveryRun) -> None:
    link = CourierLink.issue(open_run, "digest", CREATED)

    assert (link.run_id, link.tenant_id, link.unit_id, link.courier_id, link.issued_at) == (
        "r1",
        T1,
        U1,
        "c1",
        CREATED,
    )
    assert link.opens(open_run)
    assert "digest" not in repr(link)


@pytest.mark.parametrize("closed", [_FINISHED, _CANCELLED])
def test_a_saida_fechada_nao_recebe_link_e_o_que_ela_tinha_nao_abre(closed: DeliveryRun) -> None:
    before = CourierLink.issue(_PLANNED, "digest", CREATED)

    assert before.is_for(closed)
    assert not before.opens(closed)
    with pytest.raises(RunAlreadyClosedError):
        CourierLink.issue(closed, "digest", CREATED)


def test_o_link_nao_abre_outra_saida_nem_a_que_mudou_de_entregador() -> None:
    link = CourierLink.issue(_PLANNED, "digest", CREATED)
    other_courier = _PLANNED.replan(courier("c2"), _PLANNED.delivery_ids)

    assert not link.opens(run("d1", id_="r2"))
    assert not link.opens(other_courier)
    assert link.opens(other_courier.replan(courier(), _PLANNED.delivery_ids))
