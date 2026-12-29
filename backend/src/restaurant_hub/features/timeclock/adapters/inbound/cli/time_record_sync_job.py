"""O trabalho do comando `sync-timeclock`: uma parte por relógio configurado (issue #400).

Quem percorre as partes, isola a falha e dá o código de saída é `restaurant_hub/cli.py`. O texto
de cada parte só tem quantidades: nenhuma pessoa nem horário.
"""

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from functools import partial

from restaurant_hub.features.timeclock.application.dtos.commands import SyncTimeRecordsCommand
from restaurant_hub.features.timeclock.application.ports.out.access_guard import Actor
from restaurant_hub.features.timeclock.application.use_cases.sync_time_records import (
    SyncTimeRecordsUseCase,
)
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    ClockSourceId,
    TenantId,
    UnitId,
)


@dataclass(frozen=True)
class ClockAddress:
    """Um relógio da configuração do servidor."""

    tenant_id: str
    unit_id: str
    source_id: str


class TimeRecordSyncJob:
    """Lê de cada relógio tudo o que ainda não foi lido."""

    def __init__(
        self,
        clocks: Sequence[ClockAddress],
        sync_time_records: SyncTimeRecordsUseCase,
        issue_actor: Callable[[str], Actor],
    ) -> None:
        self._clocks = clocks
        self._sync_time_records = sync_time_records
        self._issue_actor = issue_actor

    def parts(self) -> Iterator[tuple[str, Callable[[], str]]]:
        """O nome de cada relógio e a chamada que o sincroniza."""
        for clock in self._clocks:
            yield (
                f"restaurante {clock.tenant_id}, unidade {clock.unit_id}, "
                f"relógio {clock.source_id}",
                partial(self._sync, clock),
            )

    def _sync(self, clock: ClockAddress) -> str:
        """Página por página: a que falha não perde as anteriores, e a próxima vez continua dela."""
        command = SyncTimeRecordsCommand(
            self._issue_actor(clock.tenant_id),
            TenantId(clock.tenant_id),
            UnitId(clock.unit_id),
            ClockSourceId(clock.source_id),
        )
        imported = conflicts = 0
        # A linha com problema no fim de uma página volta na seguinte (L-TR3): conta uma vez.
        issues: set[tuple[str, int | None]] = set()
        has_more = True
        while has_more:
            page = self._sync_time_records.execute(command)
            imported += page.imported
            conflicts += page.conflicts
            issues |= {(i.reason, i.sequence or i.line_number) for i in page.issues}
            has_more = page.has_more
        return (
            f"{imported} marcação(ões) nova(s), {conflicts} divergente(s), "
            f"{len(issues)} linha(s) com problema"
        )
