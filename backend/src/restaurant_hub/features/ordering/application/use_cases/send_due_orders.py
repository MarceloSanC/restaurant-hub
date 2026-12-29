"""Use case: levar ao caixa os pedidos de uma unidade que estão na hora (Stage 11.5).

Quem o chama é só o comando agendado. Cada pedido passa por três passos, nesta ordem, e **a rede
fica entre duas gravações, nunca dentro de uma** (ADR 11.5.0001 §2):

1. grava que a tentativa começou; se outra execução a levou antes, deixa com ela;
2. envia;
3. grava o que se soube.

Se o processo cair entre 1 e 3, o envio fica em `sending` até a hora em que a resposta é dada por
perdida, e então vira `uncertain`: não se reenvia o que talvez tenha entrado.
"""

from restaurant_hub.features.ordering.application.dtos.commands import SendDueOrdersCommand
from restaurant_hub.features.ordering.application.dtos.results import SendDueOrdersResult
from restaurant_hub.features.ordering.application.errors import OrderNotFoundError
from restaurant_hub.features.ordering.application.ports.out.access_guard import (
    PERMISSION_OPERATE_ORDERING,
    AccessGuard,
)
from restaurant_hub.features.ordering.application.ports.out.dining_table_repository import (
    DiningTableRepository,
)
from restaurant_hub.features.ordering.application.ports.out.order_repository import OrderRepository
from restaurant_hub.features.ordering.application.ports.out.product_codes import ProductCodes
from restaurant_hub.features.ordering.application.ports.out.till import (
    Till,
    TillAnswer,
    TillLine,
    TillOrder,
    TillOutcome,
)
from restaurant_hub.features.ordering.application.ports.out.till_submission_repository import (
    TillSubmissionRepository,
)
from restaurant_hub.features.ordering.domain.entities.order import Order
from restaurant_hub.features.ordering.domain.entities.till_submission import TillSubmission
from restaurant_hub.features.ordering.domain.value_objects.order_status import OrderStatus
from restaurant_hub.features.ordering.domain.value_objects.till import TillProblem, TillState
from restaurant_hub.shared.application.ports.out.clock import Clock


class SendDueOrdersUseCase:
    """Um pedido de cada vez, do mais antigo para o mais novo."""

    def __init__(  # noqa: PLR0913 — os três repositórios, os dois vizinhos, a hora e o guard
        self,
        submissions: TillSubmissionRepository,
        orders: OrderRepository,
        tables: DiningTableRepository,
        product_codes: ProductCodes,
        till: Till,
        clock: Clock,
        guard: AccessGuard,
    ) -> None:
        self._submissions = submissions
        self._orders = orders
        self._tables = tables
        self._product_codes = product_codes
        self._till = till
        self._clock = clock
        self._guard = guard

    def execute(self, command: SendDueOrdersCommand) -> SendDueOrdersResult:
        """Envia até acabar ou até o PDV falhar.

        Na primeira falha do PDV a unidade para por esta execução: os outros pedidos continuam na
        hora, e insistir com o PDV fora do ar só faria cada um deles esperar ou ficar sem certeza.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_OPERATE_ORDERING,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        due = self._submissions.list_due(command.tenant_id, command.unit_id, self._clock.now())
        ended: list[TillState] = []
        for submission in due:
            after, till_is_failing = self._advance(submission)
            ended.append(after)
            if till_is_failing:
                break
        return SendDueOrdersResult(
            sent=ended.count(TillState.SENT),
            waiting=ended.count(TillState.PENDING) + len(due) - len(ended),
            to_check=ended.count(TillState.UNCERTAIN) + ended.count(TillState.FAILED),
        )

    def _advance(self, submission: TillSubmission) -> tuple[TillState, bool]:
        """O estado do envio depois desta execução, já gravado, e se o PDV falhou agora."""
        if submission.state is TillState.SENDING:  # a tentativa de uma execução que não voltou
            return self._saved(submission.lost()), False
        order = self._orders.find_by_id(
            submission.tenant_id, submission.unit_id, submission.order_id
        )
        if order is None:  # o envio aponta para o pedido: só um dado corrompido chega aqui
            raise OrderNotFoundError(submission.order_id)
        if order.status is OrderStatus.CANCELLED:
            return self._saved(submission.withdraw()), False
        content, left_out = self._content(order)
        started = submission.start(items=len(order.items), left_out=left_out, at=self._clock.now())
        if not self._submissions.save(started) or started.state is not TillState.SENDING:
            return started.state, False  # outra execução o levou, ou não há o que enviar
        answer = self._till.send(order.tenant_id, order.unit_id, content)
        return self._saved(self._concluded(started, answer)), answer.problem in _TILL_IS_FAILING

    def _content(self, order: Order) -> tuple[TillOrder, tuple[int, ...]]:
        """O que vai ao caixa, e as posições dos itens sem código no PDV."""
        codes = self._product_codes.read(
            order.tenant_id, frozenset(item.product_id for item in order.items)
        )
        table = self._tables.find_by_id(order.tenant_id, order.unit_id, order.table_id)
        lines: list[TillLine] = []
        left_out: list[int] = []
        for position, item in enumerate(order.items, start=1):
            code = codes.get(item.product_id)
            if code is None:
                left_out.append(position)
            else:
                lines.append(TillLine(code, item.unit_price.amount, item.quantity))
        name = table.name if table is not None else ""  # mesa não se apaga
        return TillOrder(order.id, name, tuple(lines)), tuple(left_out)

    def _concluded(self, started: TillSubmission, answer: TillAnswer) -> TillSubmission:
        """A resposta do caixa → o estado do envio."""
        if answer.outcome is TillOutcome.ACCEPTED:
            return started.accepted(answer.till_order_id)
        if answer.outcome is TillOutcome.UNKNOWN or answer.problem is None:
            return started.lost()
        if answer.outcome is TillOutcome.REFUSED:
            return started.refused(answer.problem)
        return started.not_sent(answer.problem, at=self._clock.now())

    def _saved(self, submission: TillSubmission) -> TillState:
        """Grava. Se o envio já andou por outra mão nesse meio-tempo, vale o que está gravado."""
        self._submissions.save(submission)
        return submission.state


# O problema é do PDV ou da ligação, e o pedido seguinte cairia nele também. O recusado é só dele.
_TILL_IS_FAILING = frozenset(TillProblem) - {TillProblem.REFUSED}
