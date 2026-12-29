"""O envio do pedido ao caixa: os passos do comando, o que a equipe vê e o que ela decide."""

import dataclasses
from datetime import timedelta
from typing import Any

import pytest

from restaurant_hub.features.ordering.domain.entities.till_submission import (
    ANSWER_WINDOW,
    LONGEST_WAIT,
    OVERDUE_AFTER,
    SENDING_WINDOW,
    TillSettlement,
    TillSubmission,
)
from restaurant_hub.features.ordering.domain.exceptions.errors import (
    InvalidTillSubmissionError,
    TillHoldRefusedError,
    TillResendRefusedError,
    TillTaskChangedError,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import OrderId
from restaurant_hub.features.ordering.domain.value_objects.till import (
    TillProblem,
    TillState,
    TillTask,
)
from tests.unit.features.ordering.domain.support import NOW, order

pytestmark = pytest.mark.unit

_WAITING = (TillState.PENDING, TillState.SENDING)


def _sending(left_out: tuple[int, ...] = ()) -> TillSubmission:
    return TillSubmission.of(order()).start(items=3, left_out=left_out, at=NOW)


def _in(state: TillState, **changes: Any) -> TillSubmission:  # noqa: ANN401 — campos do envio
    """O envio parado em `state`, com o motivo que o estado pede."""
    problem = TillProblem.REFUSED if state in {TillState.FAILED, TillState.UNCERTAIN} else None
    due_at = NOW if state in _WAITING else None
    base = TillSubmission.of(order())
    return dataclasses.replace(
        base, **{"state": state, "due_at": due_at, "problem": problem, **changes}
    )


def test_o_registro_nasce_para_sair_ja() -> None:
    new = TillSubmission.of(order())

    assert (new.order_id, new.tenant_id, new.unit_id) == ("o1", "t1", "u1")
    assert (new.state, new.due_at, new.attempts, new.version) == (TillState.PENDING, NOW, 0, 1)
    assert new.expires_at == NOW + SENDING_WINDOW


@pytest.mark.parametrize("state", _WAITING)
def test_o_que_ninguem_levou_na_hora_aparece(state: TillState) -> None:
    """O comando parado, ou a fila presa atrás de um PDV fora do ar, não pode ficar em silêncio."""
    submission, late = _in(state), NOW + OVERDUE_AFTER

    assert not submission.needs_attention(cancelled=False, now=late - timedelta(microseconds=1))
    assert submission.needs_attention(cancelled=False, now=late)
    assert not submission.needs_attention(cancelled=True, now=late)


def test_a_tentativa_tem_hora_para_ser_dada_por_perdida() -> None:
    sending = _sending((2,))

    assert (sending.state, sending.due_at) == (TillState.SENDING, NOW + ANSWER_WINDOW)
    assert (sending.attempts, sending.left_out, sending.version) == (1, (2,), 2)


@pytest.mark.parametrize(("left_out", "problem"), [((), None), ((2,), TillProblem.NO_POS_CODE)])
def test_o_aceito_guarda_o_id_do_pdv_e_o_que_ficou_de_fora(
    left_out: tuple[int, ...], problem: TillProblem | None
) -> None:
    sent = _sending(left_out).accepted("pdv-1")

    assert (sent.state, sent.till_order_id, sent.due_at) == (TillState.SENT, "pdv-1", None)
    assert (sent.left_out, sent.problem) == (left_out, problem)
    assert sent.task(cancelled=False) is (TillTask.TYPE_ITEMS if left_out else None)


def test_nenhum_item_com_codigo_nao_sai_e_vai_para_a_equipe() -> None:
    failed = TillSubmission.of(order()).start(items=2, left_out=(1, 2), at=NOW)

    assert (failed.state, failed.problem) == (TillState.FAILED, TillProblem.NO_POS_CODE)
    assert failed.attempts == 0
    assert failed.task(cancelled=False) is TillTask.TYPE_ORDER


def test_a_espera_dobra_ate_o_teto_e_a_janela_acaba() -> None:
    submission, at, waits = TillSubmission.of(order()), NOW, []
    while submission.state is TillState.PENDING:
        submission = submission.start(items=1, left_out=(), at=at)
        submission = submission.not_sent(TillProblem.UNAVAILABLE, at=at)
        if submission.due_at is not None:
            assert submission.needs_attention(cancelled=False, now=at)
            assert not submission.needs_attention(cancelled=True, now=at)
            waits.append(submission.due_at - at)
            at = submission.due_at

    assert waits[:7] == [timedelta(minutes=m) for m in (1, 2, 4, 8, 16, 30, 30)]
    assert max(waits) == LONGEST_WAIT
    assert at <= NOW + SENDING_WINDOW < at + LONGEST_WAIT
    assert (submission.state, submission.problem) == (TillState.FAILED, TillProblem.UNAVAILABLE)
    assert submission.task(cancelled=False) is TillTask.TYPE_ORDER


def test_o_comando_parado_alem_da_janela_nao_envia() -> None:
    late = NOW + SENDING_WINDOW
    pending = TillSubmission.of(order())

    assert pending.start(items=1, left_out=(), at=late).state is TillState.SENDING
    failed = pending.start(items=1, left_out=(), at=late + timedelta(microseconds=1))
    assert (failed.state, failed.problem) == (TillState.FAILED, TillProblem.LATE)


def test_recusado_e_sem_resposta_param() -> None:
    refused, lost = _sending().refused(TillProblem.REFUSED), _sending().lost()

    assert (refused.state, refused.due_at) == (TillState.FAILED, None)
    assert (lost.state, lost.due_at) == (TillState.UNCERTAIN, None)
    assert lost.problem is TillProblem.ANSWER_LOST
    assert lost.task(cancelled=False) is TillTask.CHECK_ORDER


@pytest.mark.parametrize("state", list(TillState))
def test_cada_passo_do_comando_sai_de_um_estado_so(state: TillState) -> None:
    submission = _in(state, attempts=1)
    steps = {
        "start": lambda: submission.start(items=1, left_out=(), at=NOW),
        "withdraw": submission.withdraw,
        "accepted": lambda: submission.accepted("x"),
        "not_sent": lambda: submission.not_sent(TillProblem.BUSY, at=NOW),
        "refused": lambda: submission.refused(TillProblem.REFUSED),
        "lost": submission.lost,
    }
    allowed = set()
    for name, step in steps.items():
        try:
            step()
        except InvalidTillSubmissionError:
            continue
        allowed.add(name)

    assert allowed == {
        TillState.PENDING: {"start", "withdraw"},
        TillState.SENDING: {"accepted", "not_sent", "refused", "lost"},
    }.get(state, set())


@pytest.mark.parametrize("state", list(TillState))
def test_o_que_falta_fazer_por_estado(state: TillState) -> None:
    remove = {TillState.SENT, TillState.BY_HAND, TillState.UNCERTAIN}
    placed = {TillState.FAILED: TillTask.TYPE_ORDER, TillState.UNCERTAIN: TillTask.CHECK_ORDER}

    assert _in(state).task(cancelled=False) is placed.get(state)
    assert _in(state).task(cancelled=True) is (TillTask.REMOVE_ORDER if state in remove else None)


@pytest.mark.parametrize("state", list(TillState))
def test_acertar_so_o_que_falta(state: TillState) -> None:
    for cancelled in (False, True):
        submission = _in(state)
        expected = submission.task(cancelled=cancelled)
        for task in TillTask:
            if task is not expected:
                with pytest.raises(TillTaskChangedError):
                    submission.settle(task, cancelled=cancelled, by="bia", at=NOW)
                continue
            settled = submission.settle(task, cancelled=cancelled, by="bia", at=NOW)
            assert settled.settlement == TillSettlement(task, "bia", NOW)
            assert settled.due_at is None
            assert not settled.needs_attention(cancelled=cancelled, now=NOW)


def test_digitados_os_itens_que_faltavam_o_cancelamento_ainda_pede_para_tirar() -> None:
    sent = _sending((2,)).accepted("pdv-1")
    typed = sent.settle(TillTask.TYPE_ITEMS, cancelled=False, by="bia", at=NOW)

    assert typed.state is TillState.SENT
    assert typed.task(cancelled=False) is None
    assert typed.task(cancelled=True) is TillTask.REMOVE_ORDER
    removed = typed.settle(TillTask.REMOVE_ORDER, cancelled=True, by="bia", at=NOW)
    assert removed.task(cancelled=True) is None


def test_conferido_que_esta_la_os_itens_de_fora_ainda_faltam() -> None:
    found = _sending((2,)).lost().settle(TillTask.CHECK_ORDER, cancelled=False, by="bia", at=NOW)

    assert (found.state, found.problem) == (TillState.SENT, TillProblem.NO_POS_CODE)
    assert found.task(cancelled=False) is TillTask.TYPE_ITEMS
    typed = found.settle(TillTask.TYPE_ITEMS, cancelled=False, by="bia", at=NOW)
    assert typed.task(cancelled=False) is None


@pytest.mark.parametrize("state", list(TillState))
def test_tirar_da_fila_para_digitar_so_o_que_espera(state: TillState) -> None:
    submission = _in(state)
    with pytest.raises(TillHoldRefusedError):
        submission.hold(cancelled=True)
    if state is not TillState.PENDING:
        with pytest.raises(TillHoldRefusedError):
            submission.hold(cancelled=False)
        return

    held = submission.hold(cancelled=False)

    assert (held.state, held.problem, held.due_at) == (TillState.FAILED, TillProblem.HELD, None)
    assert held.task(cancelled=False) is TillTask.TYPE_ORDER
    assert held.resend(cancelled=False, at=NOW).state is TillState.PENDING


@pytest.mark.parametrize("state", list(TillState))
def test_reenviar_recomeca_so_o_que_parou(state: TillState) -> None:
    submission = _in(state, attempts=4, left_out=(1,))
    later = NOW + timedelta(hours=9)
    with pytest.raises(TillResendRefusedError):
        submission.resend(cancelled=True, at=later)
    if state not in {TillState.FAILED, TillState.UNCERTAIN}:
        with pytest.raises(TillResendRefusedError):
            submission.resend(cancelled=False, at=later)
        return

    again = submission.resend(cancelled=False, at=later)

    assert (again.state, again.due_at, again.attempts) == (TillState.PENDING, later, 0)
    assert (again.problem, again.left_out) == (None, ())
    assert again.expires_at == later + SENDING_WINDOW


@pytest.mark.parametrize(
    "changes",
    [
        {"state": TillState.SENT, "due_at": NOW},
        {"state": TillState.PENDING, "due_at": None},
        {"state": TillState.FAILED, "problem": None},
        {"state": TillState.UNCERTAIN, "problem": None},
        {"state": TillState.SENT, "attempts": -1},
        {"state": TillState.SENT, "version": 0},
    ],
)
def test_estado_impossivel_nao_nasce(changes: dict[str, Any]) -> None:
    with pytest.raises(InvalidTillSubmissionError):
        _in(**changes)


def test_a_identidade_e_a_do_pedido() -> None:
    one, other = TillSubmission.of(order()), TillSubmission.of(order(id=OrderId("o2")))

    assert one == one.withdraw()
    assert hash(one) == hash(one.withdraw())
    assert one != other
    assert one != "o1"
