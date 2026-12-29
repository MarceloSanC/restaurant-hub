"""O trabalho do comando `send-table-orders`: uma parte por unidade com pedido na hora (Stage 11.5).

Quem percorre as partes, isola a falha e dá o código de saída é `restaurant_hub/cli.py`. O PDV fora
do ar não é falha do comando: o pedido espera, e a equipe o vê na lista do caixa.
"""

from collections.abc import Callable, Iterator
from functools import partial

from restaurant_hub.features.ordering.application.dtos.commands import SendDueOrdersCommand
from restaurant_hub.features.ordering.application.dtos.results import DueUnitResult
from restaurant_hub.features.ordering.application.ports.out.access_guard import Actor
from restaurant_hub.features.ordering.application.use_cases.list_due_till_units import (
    ListDueTillUnitsUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.send_due_orders import (
    SendDueOrdersUseCase,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import TenantId, UnitId


class SendTableOrdersJob:
    """Leva ao PDV os pedidos de cada unidade."""

    def __init__(
        self,
        list_units: ListDueTillUnitsUseCase,
        send_orders: SendDueOrdersUseCase,
        issue_actor: Callable[[str], Actor],
    ) -> None:
        self._list_units = list_units
        self._send_orders = send_orders
        self._issue_actor = issue_actor

    def parts(self) -> Iterator[tuple[str, Callable[[], str]]]:
        """O nome de cada unidade e a chamada que envia os pedidos dela."""
        for unit in self._list_units.execute():
            yield (
                f"restaurante {unit.tenant_id}, unidade {unit.unit_id}",
                partial(self._send, unit),
            )

    def _send(self, unit: DueUnitResult) -> str:
        actor = self._issue_actor(unit.tenant_id)
        result = self._send_orders.execute(
            SendDueOrdersCommand(actor, TenantId(unit.tenant_id), UnitId(unit.unit_id))
        )
        return (
            f"{result.sent} pedido(s) no caixa, {result.waiting} esperando, "
            f"{result.to_check} para a equipe ver"
        )
