"""Entidade `TillSubmission`: o envio de um pedido ao caixa, do registro ao fim.

    pendente → enviando → enviado
        ↑ ↘        ├──→ sem certeza
        │  falhou ←┴──→ pendente (não saiu daqui: tenta de novo)

Nasce com o pedido, na mesma gravação, só na unidade com PDV ligado. **Repetir só o que com
certeza não entrou** (ADR 11.5.0001 §3): sem certeza, quem decide é uma pessoa, que olhou o caixa.

O pedido cancelado não é lido daqui: quem pergunta (`task`) diz se ele está.
"""

import dataclasses
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from restaurant_hub.features.ordering.domain.entities.order import Order
from restaurant_hub.features.ordering.domain.exceptions.errors import (
    InvalidTillSubmissionError,
    TillHoldRefusedError,
    TillResendRefusedError,
    TillTaskChangedError,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    OrderId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.ordering.domain.value_objects.till import (
    TillProblem,
    TillState,
    TillTask,
)

# Depois disto, a tentativa sem resposta é dada por perdida. Folga larga sobre os dois minutos dela.
ANSWER_WINDOW: Final = timedelta(minutes=10)
# Por quanto tempo se tenta: além disso o turno pode ser outro, e o pedido cairia no dia errado.
SENDING_WINDOW: Final = timedelta(hours=6)
# Passado disto da hora marcada, o comando não o levou: a fila está presa, e a equipe precisa ver.
OVERDUE_AFTER: Final = timedelta(minutes=5)
LONGEST_WAIT: Final = timedelta(minutes=30)
_FIRST_WAIT: Final = timedelta(minutes=1)
_DOUBLINGS: Final = 5  # 1, 2, 4, 8, 16 minutos, e então o teto

_WAITING: Final = frozenset({TillState.PENDING, TillState.SENDING})
_EXPLAINED: Final = frozenset({TillState.UNCERTAIN, TillState.FAILED})
_MAYBE_THERE: Final = frozenset({TillState.SENT, TillState.BY_HAND, TillState.UNCERTAIN})
_RESENDABLE: Final = frozenset({TillState.UNCERTAIN, TillState.FAILED})


@dataclass(frozen=True)
class TillSettlement:
    """Quem fez o que faltava no caixa, e quando."""

    task: TillTask
    settled_by: str
    settled_at: datetime


@dataclass(frozen=True, eq=False)
class TillSubmission:
    """O envio de um pedido; a identidade é a do pedido.

    Attributes:
        due_at: quando olhar de novo: a próxima tentativa, no pendente; o instante em que a
            resposta é dada por perdida, no que está sendo enviado; `None` nos outros.
        expires_at: até quando se tenta.
        attempts: quantas vezes saiu, desde o registro ou o último reenvio pedido.
        problem: o motivo da última falha, ou de itens terem ficado de fora.
        left_out: as posições dos itens sem código no PDV, que não foram, a partir de 1.
        till_order_id: o id do pedido no PDV, quando ele confirmou.
        settlement: o último acerto feito à mão.
        version: a versão gravada, para o comando e a equipe não se atropelarem.
    """

    order_id: OrderId
    tenant_id: TenantId
    unit_id: UnitId
    state: TillState
    due_at: datetime | None
    expires_at: datetime
    attempts: int = 0
    problem: TillProblem | None = None
    left_out: tuple[int, ...] = ()
    till_order_id: str | None = None
    settlement: TillSettlement | None = None
    version: int = 1

    def __post_init__(self) -> None:
        if (self.state in _WAITING) != (self.due_at is not None):
            raise InvalidTillSubmissionError("só o envio em curso tem hora para olhar de novo")
        if self.state in _EXPLAINED and self.problem is None:
            raise InvalidTillSubmissionError("falha sem motivo")
        if self.attempts < 0 or self.version < 1:
            raise InvalidTillSubmissionError("contagem negativa")

    @classmethod
    def of(cls, order: Order) -> "TillSubmission":
        """O registro do pedido recém-feito, para sair já."""
        return cls(
            order_id=order.id,
            tenant_id=order.tenant_id,
            unit_id=order.unit_id,
            state=TillState.PENDING,
            due_at=order.placed_at,
            expires_at=order.placed_at + SENDING_WINDOW,
        )

    # --- o comando -------------------------------------------------------------------------

    def start(self, *, items: int, left_out: tuple[int, ...], at: datetime) -> "TillSubmission":
        """O começo de uma tentativa com os itens que têm código, ou o fim, sem nenhum ou tarde."""
        self._expect(TillState.PENDING)
        if at > self.expires_at:
            return self._to(TillState.FAILED, problem=self.problem or TillProblem.LATE)
        if len(left_out) == items:
            return self._to(TillState.FAILED, problem=TillProblem.NO_POS_CODE)
        return self._to(
            TillState.SENDING,
            due_at=at + ANSWER_WINDOW,
            attempts=self.attempts + 1,
            left_out=left_out,
        )

    def accepted(self, till_order_id: str | None) -> "TillSubmission":
        """O PDV confirmou."""
        self._expect(TillState.SENDING)
        problem = TillProblem.NO_POS_CODE if self.left_out else None
        return self._to(TillState.SENT, problem=problem, till_order_id=till_order_id)

    def not_sent(self, problem: TillProblem, *, at: datetime) -> "TillSubmission":
        """Com certeza não entrou: espera e tenta de novo, enquanto couber na janela."""
        self._expect(TillState.SENDING)
        next_at = at + _wait_after(self.attempts)
        if next_at > self.expires_at:
            return self._to(TillState.FAILED, problem=problem)
        return self._to(TillState.PENDING, problem=problem, due_at=next_at)

    def refused(self, problem: TillProblem) -> "TillSubmission":
        """O PDV leu e não aceitou; repetir igual não muda nada."""
        self._expect(TillState.SENDING)
        return self._to(TillState.FAILED, problem=problem)

    def lost(self) -> "TillSubmission":
        """Saiu daqui, e a resposta não veio."""
        self._expect(TillState.SENDING)
        return self._to(TillState.UNCERTAIN, problem=TillProblem.ANSWER_LOST)

    def withdraw(self) -> "TillSubmission":
        """O pedido foi cancelado antes de sair."""
        self._expect(TillState.PENDING)
        return self._to(TillState.WITHDRAWN)

    # --- a equipe --------------------------------------------------------------------------

    def task(self, *, cancelled: bool) -> TillTask | None:
        """O que falta alguém fazer no caixa, ou `None`."""
        done = self.settlement.task if self.settlement is not None else None
        if cancelled:
            if self.state in _MAYBE_THERE and done is not TillTask.REMOVE_ORDER:
                return TillTask.REMOVE_ORDER
            return None
        if self.state is TillState.FAILED:
            return TillTask.TYPE_ORDER
        if self.state is TillState.UNCERTAIN:
            return TillTask.CHECK_ORDER
        if self.state is TillState.SENT and self.left_out and done is not TillTask.TYPE_ITEMS:
            return TillTask.TYPE_ITEMS
        return None

    def needs_attention(self, *, cancelled: bool, now: datetime) -> bool:
        """Se a equipe precisa ver: há o que fazer, vai se repetir, ou passou da hora de sair."""
        if self.task(cancelled=cancelled) is not None:
            return True
        if cancelled or self.due_at is None:
            return False
        retrying = self.state is TillState.PENDING and self.problem is not None
        return retrying or self.due_at + OVERDUE_AFTER <= now

    def hold(self, *, cancelled: bool) -> "TillSubmission":
        """Alguém vai digitar o pedido: ele sai da fila **antes**, para não entrar duas vezes.

        Raises:
            TillHoldRefusedError: ele não está mais à espera, ou foi cancelado.
        """
        if cancelled or self.state is not TillState.PENDING:
            raise TillHoldRefusedError
        return self._to(TillState.FAILED, problem=TillProblem.HELD)

    def settle(self, task: TillTask, *, cancelled: bool, by: str, at: datetime) -> "TillSubmission":
        """Alguém fez `task` no caixa.

        Conferido que o pedido está lá, os itens que foram deixados de fora ainda faltam.

        Raises:
            TillTaskChangedError: não é isto que falta agora.
        """
        if task is not self.task(cancelled=cancelled):
            raise TillTaskChangedError(task.value)
        settlement = TillSettlement(task, by, at)
        if task is TillTask.CHECK_ORDER and self.left_out:
            return self._to(TillState.SENT, problem=TillProblem.NO_POS_CODE, settlement=settlement)
        whole = task in {TillTask.TYPE_ORDER, TillTask.CHECK_ORDER}
        return self._to(TillState.BY_HAND if whole else self.state, settlement=settlement)

    def resend(self, *, cancelled: bool, at: datetime) -> "TillSubmission":
        """Alguém olhou o caixa, não achou o pedido e pediu para enviar de novo.

        Raises:
            TillResendRefusedError: o envio não parou, ou o pedido foi cancelado.
        """
        if cancelled or self.state not in _RESENDABLE:
            raise TillResendRefusedError
        return self._to(
            TillState.PENDING,
            due_at=at,
            expires_at=at + SENDING_WINDOW,
            attempts=0,
            problem=None,
            left_out=(),
        )

    def _expect(self, state: TillState) -> None:
        if self.state is not state:
            raise InvalidTillSubmissionError(f"o envio está em {self.state.value!r}")

    def _to(
        self,
        state: TillState,
        *,
        due_at: datetime | None = None,
        **changes: object,
    ) -> "TillSubmission":
        """O envio no estado seguinte; `due_at` nunca sobra do anterior."""
        return dataclasses.replace(
            self,
            state=state,
            due_at=due_at,
            version=self.version + 1,
            **changes,  # type: ignore[arg-type]
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, TillSubmission):
            return NotImplemented
        return self.order_id == other.order_id

    def __hash__(self) -> int:
        return hash(self.order_id)


def _wait_after(attempts: int) -> timedelta:
    """1, 2, 4, 8 e 16 minutos, e daí em diante o teto."""
    if attempts > _DOUBLINGS:
        return LONGEST_WAIT
    return _FIRST_WAIT * (1 << (attempts - 1))
