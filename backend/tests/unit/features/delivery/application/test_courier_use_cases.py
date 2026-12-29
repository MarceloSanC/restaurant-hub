"""O link do entregador sobre os fakes: o aceite da issue #407."""

from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest

from restaurant_hub.features.delivery.application.dtos.commands import (
    CancelRunCommand,
    CourierCredential,
    IssueCourierLinkCommand,
    PlannedStop,
    RecordCourierOutcomeCommand,
    RecordStopOutcomeCommand,
    RevokeCourierLinkCommand,
    UpdateRunCommand,
)
from restaurant_hub.features.delivery.application.dtos.queries import (
    GetCourierLinkQuery,
    GetCourierRunQuery,
    GetRunQuery,
)
from restaurant_hub.features.delivery.application.errors import (
    CourierLinkNotAvailableError,
    DeliveryVersionConflictError,
    RunNotFoundError,
    TooManyRequestsError,
)
from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.entities.delivery_run import DeliveryRun
from restaurant_hub.features.delivery.domain.exceptions.errors import (
    DeliveryNotInRunError,
    InvalidRunStatusError,
    RunAlreadyClosedError,
    StopAlreadySettledError,
)
from restaurant_hub.features.delivery.domain.value_objects.delivery_status import (
    DeliveryStatus,
    NotDeliveredReason,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    CourierId,
    DeliveryId,
    RunId,
)
from restaurant_hub.features.delivery.domain.value_objects.run_status import RunStatus
from restaurant_hub.features.delivery.domain.value_objects.settled_by import SettledBy
from tests.fakes.shared.fake_request_limiter import RETRY_AFTER
from tests.unit.features.delivery.application.support import LIMITS, NOW, World
from tests.unit.features.delivery.domain.support import CUSTOMER, T1, U1, U2, courier, delivery, run

pytestmark = pytest.mark.unit

_R1 = RunId("r1")
_D1, _D2, _D3 = DeliveryId("d1"), DeliveryId("d2"), DeliveryId("d3")
_ABSENT = NotDeliveredReason.CUSTOMER_ABSENT
_DELIVERED, _NOT_DELIVERED = DeliveryStatus.DELIVERED, DeliveryStatus.NOT_DELIVERED
_LATER = NOW + timedelta(minutes=20)


@pytest.fixture
def world() -> World:
    """A saída `r1` em montagem, com `d2` e depois `d1`; `d3` fica fora dela."""
    world = World()
    for id_ in ("d2", "d3"):
        world.deliveries.add(delivery(id_))
    world.couriers.add(courier("c2"))
    world.runs.add(run("d2", "d1"), [delivery(i).include_in_run() for i in ("d2", "d1")])
    return world


def _team(world: World, name: str, command: Callable[..., object], *args: object) -> Any:  # noqa: ANN401 — o result de cada use case
    return world.use_cases()[name].execute(command(world.actor, T1, U1, _R1, *args))


def _issue(world: World) -> str:
    token: str = _team(world, "issue_courier_link", IssueCourierLinkCommand).courier_token
    return token


def _depart(world: World) -> None:
    left = _stored(world).depart(courier(), NOW)
    world.runs.update(
        left, [delivery(i).include_in_run().dispatch(courier(), NOW) for i in left.delivery_ids]
    )


def _stored(world: World) -> DeliveryRun:
    found = world.runs.find_by_id(T1, U1, _R1)
    assert found is not None
    return found


def _delivery(world: World, id_: DeliveryId) -> Delivery:
    found = world.deliveries.find_by_id(T1, U1, id_)
    assert found is not None
    return found


def _see(world: World, token: str, origin: str = "10.0.0.1") -> Any:  # noqa: ANN401 — idem
    query = GetCourierRunQuery(CourierCredential(token, origin))
    return world.use_cases()["get_courier_run"].execute(query)


def _mark(
    world: World,
    token: str,
    delivery_id: DeliveryId,
    reason: NotDeliveredReason | None = None,
    origin: str = "10.0.0.1",
) -> Any:  # noqa: ANN401 — idem
    command = RecordCourierOutcomeCommand(CourierCredential(token, origin), delivery_id, reason)
    return world.use_cases()["record_courier_outcome"].execute(command)


def _on_the_street(world: World) -> str:
    token = _issue(world)
    _depart(world)
    return token


def test_o_entregador_ve_as_paradas_na_ordem_e_marca_ate_a_saida_encerrar(world: World) -> None:
    token = _issue(world)
    assert _see(world, token).status is RunStatus.PLANNED
    _depart(world)

    seen = _see(world, token)
    first = _mark(world, token, _D2, _ABSENT)
    world.clock.advance(_LATER - NOW)
    last = _mark(world, token, _D1)

    assert seen.status is RunStatus.EN_ROUTE
    assert [stop.delivery.delivery_id for stop in seen.stops] == ["d2", "d1"]
    assert seen.stops[0].delivery.customer.address == CUSTOMER.address
    assert seen.stops[0].map_url is not None
    assert (first.outcome, first.not_delivered_reason, first.run_finished) == (
        _NOT_DELIVERED,
        _ABSENT,
        False,
    )
    assert (last.outcome, last.not_delivered_reason, last.finished_at, last.run_finished) == (
        _DELIVERED,
        None,
        _LATER,
        True,
    )
    assert _delivery(world, _D2).status is _NOT_DELIVERED
    assert _delivery(world, _D1).status is _DELIVERED
    assert _stored(world).status is RunStatus.FINISHED


def test_a_equipe_ve_por_onde_cada_parada_foi_marcada(world: World) -> None:
    token = _on_the_street(world)
    _mark(world, token, _D2)
    ended = _team(world, "record_stop_outcome", RecordStopOutcomeCommand, _D1, None)

    assert [stop.settled_by for stop in ended.stops] == [SettledBy.COURIER_LINK, SettledBy.TEAM]
    seen = _team(world, "get_run", GetRunQuery)
    assert [stop.settled_by for stop in seen.stops] == [SettledBy.COURIER_LINK, SettledBy.TEAM]


def _swap(world: World) -> None:
    _issue(world)


def _revoke(world: World) -> None:
    _team(world, "revoke_courier_link", RevokeCourierLinkCommand)


def _cancel(world: World) -> None:
    _team(world, "cancel_run", CancelRunCommand, 1)


def _change_courier(world: World) -> None:
    stops = tuple(PlannedStop(d, _delivery(world, d).version) for d in (_D2, _D1))
    _team(world, "update_run", UpdateRunCommand, CourierId("c2"), stops, 1)


def _finish(world: World) -> None:
    _depart(world)
    for id_ in (_D2, _D1):
        _team(world, "record_stop_outcome", RecordStopOutcomeCommand, id_, _ABSENT)


@pytest.mark.parametrize("kill", [_swap, _revoke, _cancel, _change_courier, _finish])
def test_o_link_que_deixou_de_valer_responde_como_o_inventado(
    world: World, kill: Callable[[World], None]
) -> None:
    token = _issue(world)
    _see(world, token)
    kill(world)
    before = _stored(world)

    refusals = {
        _refusal(call, world, value, *target)
        for value in (token, "inventado", "")
        for call, *target in ((_see,), (_mark, _D1), (_mark, _D3))
    }

    assert len(refusals) == 1
    assert _stored(world) is before


def _refusal(call: Callable[..., object], *args: object) -> str:
    with pytest.raises(CourierLinkNotAvailableError) as refused:
        call(*args)
    return str(refused.value)


def test_a_equipe_sabe_desde_quando_o_link_vale(world: World) -> None:
    def since() -> object:
        return _team(world, "get_courier_link", GetCourierLinkQuery).issued_at

    assert since() is None
    _issue(world)
    assert since() == NOW
    world.clock.advance(_LATER - NOW)
    _issue(world)
    assert since() == _LATER
    _change_courier(world)
    assert since() is None
    _issue(world)
    assert since() == _LATER
    _revoke(world)
    assert since() is None
    _revoke(world)


def test_o_link_da_saida_que_nao_existe_na_unidade(world: World) -> None:
    for name, command in (
        ("issue_courier_link", IssueCourierLinkCommand),
        ("get_courier_link", GetCourierLinkQuery),
        ("revoke_courier_link", RevokeCourierLinkCommand),
    ):
        with pytest.raises(RunNotFoundError):
            _team(_with_unknown_run(world), name, command)
    assert world.links.links == {}


def _with_unknown_run(world: World) -> World:
    world.runs._runs.clear()
    return world


@pytest.mark.parametrize("close", [_cancel, _finish])
def test_saida_fechada_nao_ganha_link(world: World, close: Callable[[World], None]) -> None:
    close(world)

    with pytest.raises(RunAlreadyClosedError):
        _issue(world)
    assert world.links.links == {}


@pytest.mark.parametrize("reason", [None, _ABSENT])
@pytest.mark.parametrize("ids", [(_D2,), (_D2, _D1)])
def test_repetir_o_envio_responde_o_mesmo_e_nao_grava_de_novo(
    world: World, ids: tuple[DeliveryId, ...], reason: NotDeliveredReason | None
) -> None:
    """Também o do último desfecho, que já encerrou a saída quando o reenvio chega."""
    token = _on_the_street(world)
    first = [_mark(world, token, id_, reason) for id_ in ids][-1]
    before = _stored(world)
    world.clock.advance(_LATER - NOW)

    again = [_mark(world, token, ids[-1], reason) for _ in range(3)]

    assert again == [first] * 3
    assert _stored(world) is before


def test_a_saida_encerrada_so_responde_ao_reenvio(world: World) -> None:
    token = _on_the_street(world)
    for id_ in (_D2, _D1):
        _mark(world, token, id_)

    for id_, reason in ((_D1, _ABSENT), (_D3, None), (DeliveryId("nao-existe"), None)):
        with pytest.raises(CourierLinkNotAvailableError):
            _mark(world, token, id_, reason)
    with pytest.raises(CourierLinkNotAvailableError):
        _see(world, token)


def test_o_mesmo_desfecho_ja_marcado_pela_equipe_nao_e_erro_e_outro_e(world: World) -> None:
    token = _on_the_street(world)
    _team(world, "record_stop_outcome", RecordStopOutcomeCommand, _D2, _ABSENT)

    assert _mark(world, token, _D2, _ABSENT).outcome is _NOT_DELIVERED
    for other in (None, NotDeliveredReason.OTHER):
        with pytest.raises(StopAlreadySettledError):
            _mark(world, token, _D2, other)
    assert [stop.settled_by for stop in _stored(world).stops] == [SettledBy.TEAM, None]


@pytest.mark.parametrize(
    ("team", "answer"), [(None, _DELIVERED), (_ABSENT, StopAlreadySettledError)]
)
def test_a_equipe_que_marca_no_meio_do_envio_vence_e_ha_um_desfecho_so(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    team: NotDeliveredReason | None,
    answer: object,
) -> None:
    """A equipe grava depois de o envio do link ter lido a saída e a entrega."""
    token = _on_the_street(world)
    _interrupt(
        world,
        monkeypatch,
        lambda: _team(world, "record_stop_outcome", RecordStopOutcomeCommand, _D2, team),
    )

    if isinstance(answer, DeliveryStatus):
        assert _mark(world, token, _D2).outcome is answer
    else:
        with pytest.raises(DeliveryVersionConflictError):
            _mark(world, token, _D2)
        with pytest.raises(StopAlreadySettledError):
            _mark(world, token, _D2)

    stop = _stored(world).stop_of(_D2)
    assert stop is not None
    assert (stop.settled_by, stop.not_delivered_reason) == (SettledBy.TEAM, team)


def _interrupt(
    world: World, monkeypatch: pytest.MonkeyPatch, meanwhile: Callable[[], object]
) -> None:
    """Roda `meanwhile` uma vez, logo antes da primeira gravação de desfecho."""
    original = world.runs.close_delivery

    def close(closed: Delivery, settle: Callable[[DeliveryRun], DeliveryRun]) -> None:
        monkeypatch.setattr(world.runs, "close_delivery", original)
        meanwhile()
        original(closed, settle)

    monkeypatch.setattr(world.runs, "close_delivery", close)


def test_a_entrega_editada_no_meio_do_envio_pede_outra_tentativa(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = _on_the_street(world)
    edited = _delivery(world, _D2)

    def edit() -> None:
        world.deliveries.update(
            edited.edit(customer=CUSTOMER, amount_due=edited.amount_due, note="Outro portão")
        )

    _interrupt(world, monkeypatch, edit)

    with pytest.raises(DeliveryVersionConflictError):
        _mark(world, token, _D2)
    assert _mark(world, token, _D2).outcome is _DELIVERED


def test_a_saida_cancelada_no_meio_do_envio_responde_como_link_que_nao_vale(world: World) -> None:
    token = _issue(world)
    hit = world.limiter.hit

    def cancel_then_hit(key: str, *, limit: int) -> int | None:
        if key.startswith("run:"):
            _cancel(world)
        return hit(key, limit=limit)

    world.limiter.hit = cancel_then_hit  # type: ignore[method-assign]

    with pytest.raises(CourierLinkNotAvailableError):
        _mark(world, token, _D1)


def test_antes_de_sair_ve_mas_nao_marca(world: World) -> None:
    token = _issue(world)

    with pytest.raises(InvalidRunStatusError):
        _mark(world, token, _D1)
    assert [stop.outcome for stop in _stored(world).stops] == [None, None]


def test_o_link_so_alcanca_as_paradas_da_saida_dele(world: World) -> None:
    token = _on_the_street(world)
    world.runs.add(run("d3", id_="r2"), [delivery("d3").include_in_run()])

    for outside in (_D3, DeliveryId("nao-existe")):
        with pytest.raises(DeliveryNotInRunError):
            _mark(world, token, outside)
    assert _delivery(world, _D3).status is DeliveryStatus.PENDING


def test_o_dado_apagado_do_cliente_nao_volta_pelo_link(world: World) -> None:
    token = _on_the_street(world)
    _mark(world, token, _D2)
    world.deliveries.erase_customer_data(_LATER)

    for stop in _see(world, token).stops:
        assert (stop.delivery.customer, stop.delivery.note, stop.map_url) == (None, None, None)


def test_quem_sorteia_links_e_barrado_sem_parar_o_entregador_da_mesma_origem(
    world: World,
) -> None:
    """Issue #440: a rede da operadora é uma origem só para muitos celulares."""
    token = _on_the_street(world)
    for number in range(LIMITS.refused_per_origin):
        with pytest.raises(CourierLinkNotAvailableError):
            _see(world, f"sorteado-{number}")
    with pytest.raises(TooManyRequestsError) as refused:
        _see(world, "sorteado")
    assert refused.value.retry_after == RETRY_AFTER

    assert _see(world, token).stops
    assert _mark(world, token, _D1).outcome is _DELIVERED
    with pytest.raises(CourierLinkNotAvailableError):
        _see(world, "sorteado", origin="10.0.0.2")
    # A contagem é da origem: o link inventado não cria a dele.
    kinds = {key.partition(":")[0] for key in world.limiter.hits}
    assert kinds == {"refused", "origin", "run"}
    assert {key for key in world.limiter.hits if key.startswith("run:")} == {"run:r1"}


def test_a_origem_com_link_que_vale_tem_o_limite_dela_e_a_saida_barrada_nao_o_gasta(
    world: World,
) -> None:
    token = _on_the_street(world)
    for _ in range(LIMITS.per_run):
        _see(world, token)
    for _ in range(LIMITS.per_origin):
        with pytest.raises(TooManyRequestsError):
            _see(world, token)
    (origin,) = (key for key in world.limiter.hits if key.startswith("origin:"))
    assert world.limiter.hits[origin] == LIMITS.per_run

    world.limiter.reset()
    world.limiter.hits[origin] = LIMITS.per_origin
    with pytest.raises(TooManyRequestsError):
        _see(world, token)


def test_o_limite_da_saida_vale_de_qualquer_origem_e_so_para_ela(world: World) -> None:
    token = _on_the_street(world)
    for number in range(LIMITS.per_run):
        _see(world, token, origin=f"10.0.0.{number}")

    with pytest.raises(TooManyRequestsError):
        _mark(world, token, _D1, origin="10.0.1.1")
    world.limiter.reset()
    assert _mark(world, token, _D1, origin="10.0.1.1").outcome is _DELIVERED


def test_a_unidade_do_link_e_a_gravada_nele(world: World) -> None:
    """Um link que apontasse para a saída por outra unidade não abre nada."""
    token = _on_the_street(world)
    link = world.links.links[_R1]
    world.links.links[_R1] = type(link)(
        run_id=link.run_id,
        tenant_id=link.tenant_id,
        unit_id=U2,
        courier_id=link.courier_id,
        fingerprint=link.fingerprint,
        issued_at=link.issued_at,
    )

    with pytest.raises(CourierLinkNotAvailableError):
        _see(world, token)
