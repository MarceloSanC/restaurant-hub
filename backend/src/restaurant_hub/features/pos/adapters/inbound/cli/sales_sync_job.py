"""O trabalho do comando `sync-sales`: uma parte por unidade ligada ao PDV (Stage 10.4).

Quem percorre as partes, isola a falha e dá o código de saída é `restaurant_hub/cli.py`. Aqui se
diz quais são, com que ator cada uma roda e o que ela fez, sem valor de venda no texto.
"""

from collections.abc import Callable, Iterator
from functools import partial

from restaurant_hub.features.pos.application.dtos.commands import SyncRecentSalesCommand
from restaurant_hub.features.pos.application.dtos.results import LinkedUnitResult
from restaurant_hub.features.pos.application.errors import (
    PosConnectionMissingError,
    UnitNotLinkedError,
)
from restaurant_hub.features.pos.application.ports.out.access_guard import Actor
from restaurant_hub.features.pos.application.use_cases.list_linked_units import (
    ListLinkedUnitsUseCase,
)
from restaurant_hub.features.pos.application.use_cases.sync_recent_sales import (
    SyncRecentSalesUseCase,
)
from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId, UnitId


class SalesSyncJob:
    """Sincroniza a venda recente de cada unidade ligada."""

    def __init__(
        self,
        list_units: ListLinkedUnitsUseCase,
        sync_sales: SyncRecentSalesUseCase,
        issue_actor: Callable[[str], Actor],
    ) -> None:
        self._list_units = list_units
        self._sync_sales = sync_sales
        self._issue_actor = issue_actor

    def parts(self) -> Iterator[tuple[str, Callable[[], str]]]:
        """O nome de cada unidade e a chamada que a sincroniza."""
        for unit in self._list_units.execute():
            yield (
                f"restaurante {unit.tenant_id}, unidade {unit.unit_id}",
                partial(self._sync, unit),
            )

    def _sync(self, unit: LinkedUnitResult) -> str:
        actor = self._issue_actor(unit.tenant_id)
        try:
            result = self._sync_sales.execute(
                SyncRecentSalesCommand(actor, TenantId(unit.tenant_id), UnitId(unit.unit_id))
            )
        except (PosConnectionMissingError, UnitNotLinkedError):
            # O dono apagou as chaves ou desfez a ligação: não há o que buscar, e não é falha.
            return "sem ligação com o PDV, nada a buscar"
        return (
            f"{len(result.days)} dia(s) gravado(s), {len(result.kept_days)} mantido(s) do arquivo"
        )
