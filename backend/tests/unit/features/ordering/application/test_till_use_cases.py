"""O pedido e o caixa: o registro ao lançar, o envio pelo comando e o que a equipe vê e decide."""

import dataclasses
from datetime import timedelta
from decimal import Decimal

import pytest

from restaurant_hub.features.ordering.application.dtos.commands import (
    ChangeOrderStatusCommand,
    CloseTableServiceCommand,
    HoldTillOrderCommand,
    PlaceCustomerOrderCommand,
    PlaceOrderCommand,
    ResendTillOrderCommand,
    SendDueOrdersCommand,
    SettleTillOrderCommand,
    TableCredential,
)
from restaurant_hub.features.ordering.application.dtos.queries import (
    GetTillSendingQuery,
    ListTillOrdersQuery,
)
from restaurant_hub.features.ordering.application.dtos.results import (
    DueUnitResult,
    SendDueOrdersResult,
    TillOrderResult,
)
from restaurant_hub.features.ordering.application.errors import (
    OrderNotFoundError,
    TillSubmissionConflictError,
    TillSubmissionNotFoundError,
)
from restaurant_hub.features.ordering.application.ports.out.till import (
    TillAnswer,
    TillLine,
    TillOrder,
    TillOutcome,
)
from restaurant_hub.features.ordering.domain.entities.till_submission import (
    ANSWER_WINDOW,
    OVERDUE_AFTER,
    TillSubmission,
)
from restaurant_hub.features.ordering.domain.exceptions.errors import TillHoldRefusedError
from restaurant_hub.features.ordering.domain.value_objects.identifiers import OrderId
from restaurant_hub.features.ordering.domain.value_objects.order_status import OrderStatus
from restaurant_hub.features.ordering.domain.value_objects.till import (
    TillProblem,
    TillState,
    TillTask,
)
from tests.unit.features.ordering.application.support import (
    BUSY,
    NOW,
    O1,
    S1,
    T1,
    U1,
    World,
    line,
    seed_code,
)

pytestmark = pytest.mark.unit

_LOST = TillAnswer(TillOutcome.UNKNOWN, problem=TillProblem.ANSWER_LOST)
_REFUSED = TillAnswer(TillOutcome.REFUSED, problem=TillProblem.REFUSED)


@pytest.fixture
def world() -> World:
    return World()


def _down(problem: TillProblem = TillProblem.UNAVAILABLE) -> TillAnswer:
    return TillAnswer(TillOutcome.NOT_SENT, problem=problem)


def _place(world: World, *products: str) -> OrderId:
    lines = tuple(line(product) for product in products)
    result = world.run("place_order", PlaceOrderCommand(world.actor, T1, U1, S1, lines))
    return OrderId(result.order_id)


def _send(world: World) -> SendDueOrdersResult:
    result = world.run("send_due_orders", SendDueOrdersCommand(world.actor, T1, U1))
    assert isinstance(result, SendDueOrdersResult)
    return result


def _list(world: World) -> tuple[TillOrderResult, ...]:
    return tuple(world.run("list_till_orders", ListTillOrdersQuery(world.actor, T1, U1)))


def _move(world: World, *targets: OrderStatus) -> None:
    for target in targets:
        version = world.store.orders[O1].version
        command = ChangeOrderStatusCommand(world.actor, T1, U1, O1, target, version)
        world.run("change_order_status", command)


def _state(world: World, order_id: OrderId = O1) -> TillSubmission:
    return world.store.submissions[order_id]


# --- lançar o pedido ---------------------------------------------------------------------------


def test_sem_pdv_ligado_nada_vai_ao_caixa_e_a_mesa_segue(world: World) -> None:
    _place(world, "p1")

    assert world.store.submissions == {}
    assert _list(world) == ()
    assert _send(world) == SendDueOrdersResult(0, 0, 0)
    assert world.till.received == []


def test_diz_se_envia_pelo_criterio_do_lancamento(world: World) -> None:
    """Pedido 444a: o que a tela lê é o que decide se o pedido entra na fila."""

    def _sends() -> bool:
        query = GetTillSendingQuery(world.actor, T1, U1)
        return bool(world.use_cases()["get_till_sending"].execute(query).sends_orders)

    assert not _sends()

    world.till.connected.add((T1, U1))

    assert _sends()


def test_o_pedido_da_equipe_e_o_do_cliente_ficam_na_fila_sem_chamar_o_pdv(world: World) -> None:
    world.till.connected.add((T1, U1))
    ours = _place(world, "p1")
    credential = TableCredential(seed_code(BUSY).value, "10.0.0.1")
    command = PlaceCustomerOrderCommand(credential, S1, "k1", (line("p2"),))
    world.run("place_customer_order", command)
    world.run("place_customer_order", command)  # o envio repetido do celular

    submissions = world.store.submissions
    assert ours in submissions
    assert [s.state for s in submissions.values()] == [TillState.PENDING] * 2
    assert world.till.received == []
    assert _list(world) == ()


# --- o comando ---------------------------------------------------------------------------------


def test_o_comando_acha_a_unidade_e_leva_o_pedido_uma_vez(world: World) -> None:
    world.to_till()
    use_case = world.use_cases()["list_due_till_units"]
    assert use_case.execute() == (DueUnitResult(T1, U1),)

    assert _send(world) == SendDueOrdersResult(sent=1, waiting=0, to_check=0)
    assert _send(world) == SendDueOrdersResult(0, 0, 0)

    assert world.till.received == [
        TillOrder(O1, "2", (TillLine("PDV-9", Decimal("5.00"), 2),)),
    ]
    assert (_state(world).state, _state(world).till_order_id) == (TillState.SENT, "pdv-1")
    assert use_case.execute() == ()
    assert _list(world) == ()


def test_a_tentativa_esta_gravada_antes_de_a_rede_andar(world: World) -> None:
    world.to_till()
    during: list[TillState] = []

    def _other_run() -> None:
        during.append(_state(world).state)
        if len(during) == 1:
            assert _send(world) == SendDueOrdersResult(0, 0, 0)

    world.till.on_send = _other_run
    _send(world)

    assert during == [TillState.SENDING]


def test_quem_perde_a_disputa_nao_envia(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    world.to_till()
    monkeypatch.setattr(world.submissions, "save", lambda submission: False)

    _send(world)

    assert world.till.received == []


def test_a_equipe_que_age_durante_o_envio_nao_e_atropelada(world: World) -> None:
    world.to_till()
    other = dataclasses.replace(_state(world), state=TillState.BY_HAND, due_at=None, version=9)
    world.till.on_send = lambda: world.store.submissions.update({O1: other})

    _send(world)

    assert _state(world) is other


def test_com_o_pdv_fora_do_ar_a_unidade_para_e_tenta_mais_tarde(world: World) -> None:
    world.to_till()
    world.clock.advance(timedelta(seconds=1))
    second = _place(world, "p1")
    world.till.answers = [_down()]

    assert _send(world) == SendDueOrdersResult(sent=0, waiting=2, to_check=0)
    assert len(world.till.received) == 1
    assert _state(world, second).state is TillState.PENDING

    (shown,) = _list(world)
    assert (shown.order_id, shown.state, shown.task) == (O1, "pending", None)
    assert (shown.problem, shown.next_attempt_at) == (
        "unavailable",
        world.clock.now() + timedelta(minutes=1),
    )

    world.clock.advance(timedelta(minutes=1))
    assert _send(world) == SendDueOrdersResult(sent=2, waiting=0, to_check=0)
    assert _list(world) == ()


def test_o_recusado_nao_para_os_outros(world: World) -> None:
    world.to_till()
    world.clock.advance(timedelta(seconds=1))
    _place(world, "p1")
    world.till.answers = [_REFUSED]

    assert _send(world) == SendDueOrdersResult(sent=1, waiting=0, to_check=1)
    (shown,) = _list(world)
    assert (shown.order_id, shown.task, shown.problem) == (O1, "type_order", "refused")


def test_a_resposta_perdida_nao_se_repete_sozinha(world: World) -> None:
    world.to_till()
    world.till.answers = [_LOST]

    assert _send(world) == SendDueOrdersResult(sent=0, waiting=0, to_check=1)
    world.clock.advance(timedelta(days=1))
    _send(world)

    assert len(world.till.received) == 1
    (shown,) = _list(world)
    assert (shown.state, shown.task, shown.problem) == ("uncertain", "check_order", "answer_lost")
    assert shown.next_attempt_at is None


def test_o_processo_que_caiu_no_meio_vira_duvida_e_nao_reenvio(world: World) -> None:
    submission = world.to_till()
    world.store.submissions[O1] = submission.start(items=1, left_out=(), at=NOW)

    world.clock.advance(ANSWER_WINDOW - timedelta(seconds=1))
    assert _send(world) == SendDueOrdersResult(0, 0, 0)
    world.clock.advance(timedelta(seconds=1))
    assert _send(world) == SendDueOrdersResult(sent=0, waiting=0, to_check=1)

    assert world.till.received == []
    assert _state(world).state is TillState.UNCERTAIN


def test_produto_sem_codigo_fica_de_fora_com_o_motivo_e_o_resto_vai(world: World) -> None:
    world.to_till()
    world.store.submissions.clear()
    del world.product_codes.codes["p2"]
    order_id = _place(world, "p2", "p1")

    _send(world)

    (sent,) = world.till.received
    assert [item.pos_code for item in sent.lines] == ["PDV-1"]
    (shown,) = _list(world)
    assert (shown.order_id, shown.task, shown.problem) == (order_id, "type_items", "no_pos_code")
    assert [(i.name, i.pos_code, i.left_out) for i in shown.items] == [
        ("Suco", None, True),
        ("Moqueca", "PDV-1", False),
    ]

    # Cadastrado o código depois, a equipe já o vê ao digitar.
    world.product_codes.codes["p2"] = "PDV-2"
    assert _list(world)[0].items[0].pos_code == "PDV-2"


def test_nenhum_produto_com_codigo_nao_chama_o_pdv(world: World) -> None:
    world.to_till()
    world.product_codes.codes.clear()

    assert _send(world) == SendDueOrdersResult(sent=0, waiting=0, to_check=1)
    assert world.till.received == []
    assert _list(world)[0].problem == "no_pos_code"


def test_cancelado_antes_de_sair_nao_vai(world: World) -> None:
    world.to_till()
    _move(world, OrderStatus.CANCELLED)

    _send(world)

    assert world.till.received == []
    assert _state(world).state is TillState.WITHDRAWN
    assert _list(world) == ()


def test_cancelado_depois_de_enviado_diz_o_que_fazer_no_caixa(world: World) -> None:
    world.to_till()
    _send(world)
    _move(world, OrderStatus.CANCELLED)

    (shown,) = _list(world)
    assert (shown.task, shown.till_order_id, shown.order_status) == (
        "remove_order",
        "pdv-1",
        "cancelled",
    )
    world.run(
        "settle_till_order",
        SettleTillOrderCommand(world.actor, T1, U1, O1, TillTask.REMOVE_ORDER, shown.version),
    )
    assert _list(world) == ()


def test_com_o_pdv_fora_do_ar_da_para_preparar_entregar_e_encerrar(world: World) -> None:
    world.to_till()
    world.till.answers = [_down()]
    _send(world)

    _move(world, OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.DELIVERED)
    world.run("close_table_service", CloseTableServiceCommand(world.actor, T1, U1, S1))

    # Encerrada a mesa, o pedido ainda chega ao caixa.
    world.clock.advance(timedelta(minutes=1))
    assert _send(world).sent == 1


# --- a equipe ----------------------------------------------------------------------------------


def test_acertar_grava_quem_e_sai_da_lista(world: World) -> None:
    world.to_till()
    world.till.answers = [_LOST]
    _send(world)
    version = _list(world)[0].version

    command = SettleTillOrderCommand(world.actor, T1, U1, O1, TillTask.CHECK_ORDER, version)
    world.run("settle_till_order", command)

    settlement = _state(world).settlement
    assert settlement is not None
    assert (settlement.task, settlement.settled_by) == (TillTask.CHECK_ORDER, "ana")
    assert _state(world).state is TillState.BY_HAND
    assert _list(world) == ()
    with pytest.raises(TillSubmissionConflictError):
        world.run("settle_till_order", command)


def test_tirar_da_fila_antes_de_digitar_nao_deixa_o_pedido_entrar_duas_vezes(
    world: World,
) -> None:
    world.to_till()
    world.till.answers = [_down()]
    _send(world)
    (waiting,) = _list(world)

    world.run("hold_till_order", HoldTillOrderCommand(world.actor, T1, U1, O1, waiting.version))
    world.clock.advance(timedelta(hours=1))
    _send(world)

    assert len(world.till.received) == 1
    (shown,) = _list(world)
    assert (shown.task, shown.problem) == ("type_order", "held")
    again = HoldTillOrderCommand(world.actor, T1, U1, O1, shown.version)
    with pytest.raises(TillHoldRefusedError):
        world.run("hold_till_order", again)
    command = SettleTillOrderCommand(world.actor, T1, U1, O1, TillTask.TYPE_ORDER, shown.version)
    world.run("settle_till_order", command)
    assert _list(world) == ()


def test_com_o_comando_parado_a_fila_aparece_para_a_equipe(world: World) -> None:
    world.to_till()
    assert _list(world) == ()

    world.clock.advance(OVERDUE_AFTER)

    (shown,) = _list(world)
    assert (shown.state, shown.task, shown.problem) == ("pending", None, None)


def test_reenviar_depois_de_conferir(world: World) -> None:
    world.to_till()
    world.till.answers = [_LOST]
    _send(world)
    version = _list(world)[0].version

    world.run("resend_till_order", ResendTillOrderCommand(world.actor, T1, U1, O1, version))
    assert _send(world).sent == 1

    assert [order.order_id for order in world.till.received] == [O1, O1]


@pytest.mark.parametrize("name", ["settle_till_order", "resend_till_order", "hold_till_order"])
def test_envio_que_nao_existe_ou_que_andou(
    world: World, name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _command(version: int) -> object:
        if name == "hold_till_order":
            return HoldTillOrderCommand(world.actor, T1, U1, O1, version)
        if name == "resend_till_order":
            return ResendTillOrderCommand(world.actor, T1, U1, O1, version)
        return SettleTillOrderCommand(world.actor, T1, U1, O1, TillTask.TYPE_ORDER, version)

    with pytest.raises(TillSubmissionNotFoundError):
        world.run(name, _command(1))
    world.to_till()
    world.till.answers = [_down() if name == "hold_till_order" else _REFUSED]
    _send(world)
    version = _state(world).version
    with pytest.raises(TillSubmissionConflictError):
        world.run(name, _command(version - 1))
    monkeypatch.setattr(world.submissions, "save", lambda submission: False)
    with pytest.raises(TillSubmissionConflictError):
        world.run(name, _command(version))
    world.store.orders.clear()
    with pytest.raises(OrderNotFoundError):
        world.run(name, _command(version))


def test_envio_sem_o_pedido_e_dado_corrompido(world: World) -> None:
    world.to_till()
    world.store.orders.clear()

    with pytest.raises(OrderNotFoundError):
        _send(world)


def test_o_pedido_cancelado_entre_as_duas_leituras_nao_aparece(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.to_till()
    world.till.answers = [_down()]
    _send(world)
    stale = world.submissions.list_open(T1, U1, world.clock.now())
    _move(world, OrderStatus.CANCELLED)
    monkeypatch.setattr(world.submissions, "list_open", lambda *_: stale)

    assert _list(world) == ()
