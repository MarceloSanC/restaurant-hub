"""As saídas sobre os fakes: o aceite da issue #386 e as rotas da entrega sozinha."""

import dataclasses
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest

from restaurant_hub.features.delivery.application.dtos.commands import (
    CancelRunCommand,
    CompleteDeliveryCommand,
    CreateRunCommand,
    DepartRunCommand,
    DispatchDeliveryCommand,
    FailDeliveryCommand,
    PlannedStop,
    RecordStopOutcomeCommand,
    UpdateDeliveryCommand,
    UpdateRunCommand,
)
from restaurant_hub.features.delivery.application.dtos.queries import GetRunQuery, ListRunsQuery
from restaurant_hub.features.delivery.application.dtos.results import DeliveryResult, RunResult
from restaurant_hub.features.delivery.application.errors import (
    CourierNotFoundError,
    DeliveryInOpenRunError,
    DeliveryNotFoundError,
    DeliveryVersionConflictError,
    RunNotFoundError,
    RunVersionConflictError,
)
from restaurant_hub.features.delivery.domain.exceptions.errors import (
    CustomerDataErasedError,
    DeliveryNotInRunError,
    EmptyRunError,
    InactiveCourierError,
    InvalidDeliveryTransitionError,
    InvalidRunStatusError,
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
from tests.unit.features.delivery.application.support import DETAILS, NOW, World
from tests.unit.features.delivery.domain.support import T1, U1, U2, courier, delivery

pytestmark = pytest.mark.unit

_ABSENT = NotDeliveredReason.CUSTOMER_ABSENT
_PENDING, _EN_ROUTE = DeliveryStatus.PENDING, DeliveryStatus.EN_ROUTE
_LATER = NOW + timedelta(minutes=20)


@pytest.fixture
def world() -> World:
    """O mundo dos use cases, com `d1`, `d2` e `d3` pendentes."""
    world = World()
    world.deliveries.add(delivery("d2"))
    world.deliveries.add(delivery("d3"))
    return world


def _run(world: World, name: str, command: Callable[..., object], *args: object) -> Any:  # noqa: ANN401 — o result de cada use case
    return world.use_cases()[name].execute(command(world.actor, T1, U1, *args))


def _ids(*raw: str) -> tuple[DeliveryId, ...]:
    return tuple(DeliveryId(item) for item in raw)


def _stops(world: World, *raw: str) -> tuple[PlannedStop, ...]:
    """As paradas pedidas, cada uma na versão gravada."""
    found = {i: world.deliveries.find_by_id(T1, U1, DeliveryId(i)) for i in raw}
    return tuple(PlannedStop(DeliveryId(i), d.version if d else 1) for i, d in found.items())


def _create(world: World, *ids: str, by: str = "c1") -> RunResult:
    result = _run(world, "create_run", CreateRunCommand, CourierId(by), _stops(world, *ids))
    assert isinstance(result, RunResult)
    return result


def _depart(world: World, run: RunResult) -> RunResult:
    result = _run(world, "depart_run", DepartRunCommand, RunId(run.run_id), run.version)
    assert isinstance(result, RunResult)
    return result


def _update(world: World, run: RunResult, *ids: str, by: str = "c1") -> RunResult:
    result = _run(
        world,
        "update_run",
        UpdateRunCommand,
        RunId(run.run_id),
        CourierId(by),
        _stops(world, *ids),
        run.version,
    )
    assert isinstance(result, RunResult)
    return result


def _settle(
    world: World, run: RunResult, id_: str, reason: NotDeliveredReason | None = None
) -> RunResult:
    result = _run(
        world,
        "record_stop_outcome",
        RecordStopOutcomeCommand,
        RunId(run.run_id),
        DeliveryId(id_),
        reason,
    )
    assert isinstance(result, RunResult)
    return result


def _get(world: World, run: RunResult) -> RunResult:
    result = _run(world, "get_run", GetRunQuery, RunId(run.run_id))
    assert isinstance(result, RunResult)
    return result


def _alone(world: World, name: str, id_: str, *args: object) -> DeliveryResult:
    """A rota da entrega sozinha, sobre a versão gravada."""
    commands = {
        "dispatch_delivery": DispatchDeliveryCommand,
        "complete_delivery": CompleteDeliveryCommand,
        "fail_delivery": FailDeliveryCommand,
    }
    version = _stored(world, id_).version
    result = _run(world, name, commands[name], DeliveryId(id_), *args, version)
    assert isinstance(result, DeliveryResult)
    return result


def _stored(world: World, id_: str) -> Any:  # noqa: ANN401 — a entidade, já conferida
    found = world.deliveries.find_by_id(T1, U1, DeliveryId(id_))
    assert found is not None
    return found


def _order(run: RunResult) -> list[str]:
    return [stop.delivery.delivery_id for stop in run.stops]


# --- montar e sair ---------------------------------------------------------------------------


def test_monta_na_ordem_escolhida_com_o_link_de_cada_parada(world: World) -> None:
    run = _create(world, "d2", "d1")

    assert (run.status, run.courier_id, run.created_at, run.version) == (
        RunStatus.PLANNED,
        "c1",
        NOW,
        1,
    )
    assert _order(run) == ["d2", "d1"]
    assert {stop.delivery.status for stop in run.stops} == {_PENDING}
    assert run.stops[0].map_url == (
        "https://www.google.com/maps/dir/?api=1&destination=Rua%20das%20Flores%2C%2010"
    )
    assert _get(world, run) == run


def test_o_link_nao_leva_nome_nem_telefone_e_o_repr_nao_mostra_o_endereco(world: World) -> None:
    """O quarto critério da issue #386."""
    run = _create(world, "d1")
    url = run.stops[0].map_url
    assert url is not None

    for secret in ("Maria", "Souza", "98888", "7777", "Port"):
        assert secret not in url
    assert "Flores" not in repr(run)


def test_reordena_inclui_e_retira_antes_de_sair(world: World) -> None:
    world.couriers.add(courier("c2"))
    run = _create(world, "d1", "d2")

    changed = _update(world, run, "d3", "d1", by="c2")

    assert (_order(changed), changed.courier_id, changed.version) == (["d3", "d1"], "c2", 2)
    # A que fica não muda; a retirada continua pendente e livre.
    assert (_stored(world, "d1").version, _stored(world, "d2").status) == (2, _PENDING)
    assert _order(_create(world, "d2")) == ["d2"]


def test_sair_poe_todas_em_rota_com_o_entregador_e_a_hora(world: World) -> None:
    left = _depart(world, _create(world, "d1", "d2"))

    assert (left.status, left.departed_at, left.finished_at) == (RunStatus.EN_ROUTE, NOW, None)
    for stop in left.stops:
        assert (stop.delivery.status, stop.delivery.courier_id) == (_EN_ROUTE, "c1")
        assert stop.delivery.dispatched_at == NOW
    with pytest.raises(InvalidRunStatusError):
        _update(world, left, "d1")


def test_cancelar_solta_as_entregas(world: World) -> None:
    run = _create(world, "d1")

    cancelled = _run(world, "cancel_run", CancelRunCommand, RunId(run.run_id), 1)

    assert (cancelled.status, cancelled.finished_at) == (RunStatus.CANCELLED, NOW)
    assert _stored(world, "d1").status is _PENDING
    assert _depart(world, _create(world, "d1")).status is RunStatus.EN_ROUTE


def test_vazia_nao_sai(world: World) -> None:
    with pytest.raises(EmptyRunError):
        _depart(world, _create(world))


# --- uma entrega, uma saída aberta -----------------------------------------------------------


def test_a_mesma_entrega_nao_entra_em_duas_saidas_abertas(world: World) -> None:
    """O primeiro critério da issue #386; a corrida está na integração."""
    _create(world, "d1")
    other = _create(world, "d2")

    with pytest.raises(DeliveryInOpenRunError):
        _create(world, "d1")
    with pytest.raises(DeliveryInOpenRunError):
        _update(world, other, "d2", "d1")
    with pytest.raises(DeliveryInOpenRunError):
        _alone(world, "dispatch_delivery", "d1", CourierId("c1"))

    assert _stored(world, "d1").status is _PENDING
    assert _order(_get(world, other)) == ["d2"]


def test_quem_ia_cancelar_sem_saber_da_saida_e_recusado(world: World) -> None:
    _create(world, "d1")

    with pytest.raises(DeliveryVersionConflictError, match="esperada 1, atual 2"):
        _run(world, "fail_delivery", FailDeliveryCommand, DeliveryId("d1"), _ABSENT, 1)


# --- desfechos -------------------------------------------------------------------------------


def test_o_ultimo_desfecho_encerra_e_a_nao_entregue_vai_em_outra(world: World) -> None:
    """O segundo critério da issue #386, até a segunda tentativa dar certo."""
    first = _depart(world, _create(world, "d1", "d2"))
    halfway = _settle(world, first, "d1", _ABSENT)
    world.clock.advance(timedelta(minutes=20))
    ended = _settle(world, first, "d2")

    assert (halfway.status, halfway.finished_at) == (RunStatus.EN_ROUTE, None)
    assert (ended.status, ended.finished_at) == (RunStatus.FINISHED, _LATER)

    # O endereço errado se corrige antes de sair de novo.
    second = _create(world, "d1")
    _run(world, "update_delivery", UpdateDeliveryCommand, DeliveryId("d1"), DETAILS, 5)
    done = _settle(world, _depart(world, second), "d1")

    assert (done.status, done.stops[0].outcome) == (RunStatus.FINISHED, DeliveryStatus.DELIVERED)
    kept = _get(world, first).stops[0]
    assert (kept.outcome, kept.not_delivered_reason, kept.finished_at) == (
        DeliveryStatus.NOT_DELIVERED,
        _ABSENT,
        NOW,
    )
    assert kept.delivery.status is DeliveryStatus.DELIVERED


def test_a_nao_entregue_espera_a_saida_dela_encerrar(world: World) -> None:
    left = _depart(world, _create(world, "d1", "d2"))
    _settle(world, left, "d1", _ABSENT)

    with pytest.raises(DeliveryInOpenRunError):
        _create(world, "d1")

    assert _stored(world, "d1").status is DeliveryStatus.NOT_DELIVERED


def test_so_a_parada_a_espera_recebe_desfecho(world: World) -> None:
    planned = _create(world, "d3")
    with pytest.raises(InvalidRunStatusError):
        _settle(world, planned, "d3", _ABSENT)
    left = _depart(world, _create(world, "d1"))
    with pytest.raises(DeliveryNotInRunError):
        _settle(world, left, "d3")
    _settle(world, left, "d1")
    with pytest.raises(StopAlreadySettledError):
        _settle(world, left, "d1", _ABSENT)

    assert _stored(world, "d1").status is DeliveryStatus.DELIVERED
    assert _stored(world, "d3").status is _PENDING


# --- a entrega sozinha e a saída não discordam -----------------------------------------------


def test_despachar_sozinha_abre_uma_saida_de_uma_parada(world: World) -> None:
    sent = _alone(world, "dispatch_delivery", "d1", CourierId("c1"))
    (run,) = _day(world, None).runs

    assert (sent.status, sent.version) == (_EN_ROUTE, 2)
    assert (run.status, run.courier_id, run.departed_at) == (RunStatus.EN_ROUTE, "c1", NOW)
    assert [stop.delivery for stop in run.stops] == [sent]


@pytest.mark.parametrize("reason", [None, _ABSENT])
def test_encerrar_pela_rota_da_entrega_acerta_a_saida(
    world: World, reason: NotDeliveredReason | None
) -> None:
    run = _depart(world, _create(world, "d1", "d2"))

    for id_ in ("d1", "d2"):
        if reason is None:
            closed = _alone(world, "complete_delivery", id_)
        else:
            closed = _alone(world, "fail_delivery", id_, reason)
        stop = next(s for s in _get(world, run).stops if s.delivery.delivery_id == id_)
        assert (stop.outcome, stop.not_delivered_reason, stop.finished_at) == (
            closed.status,
            reason,
            NOW,
        )

    assert _get(world, run).status is RunStatus.FINISHED


def test_cancelar_a_entrega_antes_de_sair_a_tira_da_saida(world: World) -> None:
    run = _create(world, "d1", "d2")
    _alone(world, "fail_delivery", "d1", NotDeliveredReason.CANCELLED)

    changed = _get(world, run)

    assert (_order(changed), changed.status, changed.version) == (["d2"], RunStatus.PLANNED, 2)
    with pytest.raises(RunVersionConflictError):
        _depart(world, run)


# --- recusas ---------------------------------------------------------------------------------


def test_entregador_inativo_ou_de_outra_unidade_e_recusado(world: World) -> None:
    """O terceiro critério da issue #386, ao montar, ao trocar e ao sair."""
    world.couriers.add(courier("inativo", active=False))
    world.couriers.add(courier("de-fora", unit=U2))
    run = _create(world, "d1")

    for by, refusal in (("inativo", InactiveCourierError), ("de-fora", CourierNotFoundError)):
        with pytest.raises(refusal):
            _create(world, "d2", by=by)
        with pytest.raises(refusal):
            _update(world, run, "d1", by=by)
    world.couriers.update(courier().edit(name="João", phone=courier().phone, active=False))
    with pytest.raises(InactiveCourierError):
        _depart(world, run)

    assert (_get(world, run), _stored(world, "d2").version) == (run, 1)


def test_entrega_que_nao_pode_entrar_e_recusada_inteira(world: World) -> None:
    world.deliveries.add(delivery("de-fora", unit=U2))
    _settle(world, _depart(world, _create(world, "d3")), "d3")
    run = _create(world)

    for id_, refusal in (
        ("de-fora", DeliveryNotFoundError),
        ("nada", DeliveryNotFoundError),
        ("d3", InvalidDeliveryTransitionError),
    ):
        with pytest.raises(refusal):
            _create(world, "d1", id_)
        with pytest.raises(refusal):
            _update(world, run, "d1", id_)

    assert _stored(world, "d1").version == 1


def test_quem_monta_diz_sobre_que_versao_de_cada_entrega_decidiu(world: World) -> None:
    """A entrega que outra pessoa cancelou não volta a pendente por uma tela atrasada."""
    run, seen = _create(world, "d2"), _stops(world, "d1", "d2")
    _alone(world, "fail_delivery", "d1", NotDeliveredReason.CANCELLED)
    cancelled = _stored(world, "d1")

    with pytest.raises(DeliveryVersionConflictError, match="esperada 1, atual 2"):
        _run(world, "create_run", CreateRunCommand, CourierId("c1"), seen[:1])
    with pytest.raises(DeliveryVersionConflictError, match="esperada 1, atual 2"):
        _run(world, "update_run", UpdateRunCommand, RunId(run.run_id), CourierId("c1"), seen, 1)

    assert dataclasses.asdict(_stored(world, "d1")) == dataclasses.asdict(cancelled)
    assert _get(world, run) == run


def test_a_entrega_apagada_na_montagem_nao_sai(world: World) -> None:
    """O prazo venceu entre montar e sair; tirada da lista, a saída segue."""
    run = _create(world, "d1", "d2")
    stored = _stored(world, "d1")
    erased = dataclasses.replace(stored, customer=None, note=None, version=stored.version + 1)
    world.deliveries.update(erased)

    with pytest.raises(CustomerDataErasedError):
        _depart(world, run)

    assert _stored(world, "d2").status is _PENDING
    assert _depart(world, _update(world, run, "d2")).status is RunStatus.EN_ROUTE


def test_o_desfecho_de_uma_saida_nao_alcanca_a_outra(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A entrega falha na primeira e sai na segunda entre as duas leituras do pedido."""
    first = _depart(world, _create(world, "d1"))
    second: list[RunResult] = []
    read = world.deliveries.list_by_ids

    def read_late(*args: Any) -> Any:  # noqa: ANN401 — repassa a leitura do fake
        monkeypatch.undo()
        _settle(world, first, "d1", _ABSENT)
        second.append(_depart(world, _create(world, "d1")))
        return read(*args)

    monkeypatch.setattr(world.deliveries, "list_by_ids", read_late)
    with pytest.raises(StopAlreadySettledError):
        _settle(world, first, "d1")

    assert _get(world, second[0]) == second[0]
    assert _stored(world, "d1").status is _EN_ROUTE


def test_toda_mudanca_confere_a_unidade_e_a_versao(world: World) -> None:
    run_id = RunId(_create(world, "d1").run_id)
    changes: list[tuple[str, Callable[..., object], tuple[object, ...]]] = [
        ("update_run", UpdateRunCommand, (CourierId("c1"), _stops(world, "d1"), 7)),
        ("depart_run", DepartRunCommand, (7,)),
        ("cancel_run", CancelRunCommand, (7,)),
    ]
    for name, command, args in changes:
        with pytest.raises(RunVersionConflictError, match="esperada 7, atual 1"):
            _run(world, name, command, run_id, *args)
        with pytest.raises(RunNotFoundError):
            _run(world, name, command, RunId("nada"), *args)
    with pytest.raises(RunNotFoundError):
        _run(world, "get_run", GetRunQuery, RunId("nada"))
    with pytest.raises(RunNotFoundError):
        _run(
            world, "record_stop_outcome", RecordStopOutcomeCommand, RunId("nada"), *_ids("d1"), None
        )


# --- lista e prazo de guarda -----------------------------------------------------------------


def _day(world: World, day: date | None) -> Any:  # noqa: ANN401 — `RunDayResult`
    return _run(world, "list_runs", ListRunsQuery, day)


def test_a_lista_e_a_do_dia_da_unidade(world: World) -> None:
    """À 1h UTC do dia 29 ainda é dia 28 em São Paulo."""
    first = _create(world, "d1")
    world.clock.advance(datetime(2026, 12, 29, 1, tzinfo=UTC) - NOW)
    second = _create(world, "d2")

    today = _day(world, None)

    assert (today.day, today.runs) == (date(2026, 12, 28), (first, second))
    assert _day(world, date(2026, 12, 29)).runs == ()


def test_a_saida_das_23h_ainda_na_rua_esta_na_lista_de_hoje_as_00h01(world: World) -> None:
    """Issue #440. Em São Paulo, 23h do dia 28 é 2h UTC do dia 29."""
    world.clock.advance(datetime(2026, 12, 29, 2, tzinfo=UTC) - NOW)
    left = _depart(world, _create(world, "d1"))
    planned = _create(world, "d2")
    cancelled = _create(world, "d3")
    _run(world, "cancel_run", CancelRunCommand, RunId(cancelled.run_id), cancelled.version)
    world.clock.advance(timedelta(hours=1, minutes=1))

    today = _day(world, None)

    assert (today.day, today.runs) == (date(2026, 12, 29), ())
    assert today.open_from_previous_days == (left, planned)
    assert today.open_from_previous_days_total == len(today.open_from_previous_days)
    assert _day(world, date(2026, 12, 29)) == today
    # A do dia em que ela foi aberta não muda, nem a de amanhã a traz.
    yesterday = _day(world, date(2026, 12, 28))
    assert [run.run_id for run in yesterday.runs[:2]] == [left.run_id, planned.run_id]
    for other in (yesterday, _day(world, date(2026, 12, 30))):
        assert (other.open_from_previous_days, other.open_from_previous_days_total) == ((), 0)


def test_o_endereco_apagado_deixa_a_parada_sem_link(world: World) -> None:
    run = _create(world, "d1")
    world.deliveries.erase_customer_data(NOW)

    (stop,) = _get(world, run).stops

    assert (stop.delivery.customer, stop.map_url) == (None, None)
