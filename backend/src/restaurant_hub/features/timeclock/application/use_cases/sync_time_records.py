"""Use case: ler do relógio as marcações novas (Stage 7.4, ADR 7.4.0001).

Uma chamada lê **uma** página e a grava numa operação só: se a seguinte falhar, o que já veio
está guardado e o cursor sabe continuar. Quem chama repete enquanto `has_more`.

Quem o chama é a rota, com o gerente, ou o comando agendado, com o ator de sistema (issue #400).
"""

import logging
from datetime import timedelta
from typing import Final

from restaurant_hub.features.timeclock.application.dtos.commands import SyncTimeRecordsCommand
from restaurant_hub.features.timeclock.application.dtos.results import LineIssueResult, SyncResult
from restaurant_hub.features.timeclock.application.errors import (
    TimeRecordSourceNotConfiguredError,
)
from restaurant_hub.features.timeclock.application.ports.out.access_guard import (
    PERMISSION_MANAGE_ATTENDANCE,
    AccessGuard,
)
from restaurant_hub.features.timeclock.application.ports.out.clock_source_catalog import (
    ClockSourceCatalog,
)
from restaurant_hub.features.timeclock.application.ports.out.time_record_repository import (
    StoredClockSource,
    TimeRecordImport,
    TimeRecordRepository,
)
from restaurant_hub.features.timeclock.application.ports.out.time_record_source import (
    ClockSourceRef,
    TimeRecordSource,
)
from restaurant_hub.features.timeclock.application.ports.out.unit_timezone_port import (
    UnitTimezonePort,
)
from restaurant_hub.features.timeclock.application.use_cases._reading import zone_of
from restaurant_hub.features.timeclock.domain.entities.time_record import TimeRecord
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import PersonRef
from restaurant_hub.shared.application.ports.out.clock import Clock

logger = logging.getLogger(__name__)

# Cinco anos, com folga de bissextos (`attendance.md` §7). O que já passou do prazo não entra:
# guardá-lo seria trazer dado pessoal só para apagar.
RETENTION: Final = timedelta(days=1827)


class SyncTimeRecordsUseCase:
    """Continua a leitura de uma fonte de onde ela parou."""

    def __init__(  # noqa: PLR0913 — a fonte, onde guardar, e o que as duas pontas exigem
        self,
        source: TimeRecordSource,
        catalog: ClockSourceCatalog,
        records: TimeRecordRepository,
        timezones: UnitTimezonePort,
        clock: Clock,
        guard: AccessGuard,
    ) -> None:
        self._source = source
        self._catalog = catalog
        self._records = records
        self._timezones = timezones
        self._clock = clock
        self._guard = guard

    def execute(self, command: SyncTimeRecordsCommand) -> SyncResult:
        """O que esta página trouxe.

        Raises:
            TimeRecordSourceNotConfiguredError: a unidade não tem esta fonte.
            TimeRecordSourceError: a fonte não pôde ser lida; nada foi gravado.
            UnitTimezoneUnavailableError: sem o fuso da unidade.
            ClockSourceUnitMismatchError: a fonte já guardou marcações de outra unidade.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_ATTENDANCE,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        tenant_id, unit_id, source_id = command.tenant_id, command.unit_id, command.source_id
        configured = self._catalog.list_unit_sources(tenant_id, unit_id)
        if source_id not in {source.source_id for source in configured}:
            raise TimeRecordSourceNotConfiguredError(
                f"a fonte {source_id!r} não está configurada para esta unidade"
            )
        zone = zone_of(self._timezones, tenant_id, unit_id)
        stored = {s.source_id: s for s in self._records.list_sources(tenant_id, unit_id)}
        known = stored.get(source_id)

        batch = self._source.fetch_after(
            ClockSourceRef(tenant_id, source_id, zone.key),
            known.last_sequence if known is not None else None,
        )
        now = self._clock.now()
        outcome = self._records.import_records(
            TimeRecordImport(
                source=StoredClockSource(
                    tenant_id=tenant_id,
                    unit_id=unit_id,
                    source_id=source_id,
                    last_sequence=batch.last_sequence,
                    covered_until=batch.covered_until,
                    last_synced_at=now,
                ),
                records=tuple(
                    TimeRecord(
                        tenant_id=tenant_id,
                        source_id=source_id,
                        sequence=record.sequence,
                        punched_at=record.punched_at,
                        person_ref=PersonRef(record.person_ref),
                    )
                    for record in batch.records
                    if record.punched_at >= now - RETENTION
                ),
            )
        )
        if outcome.conflicts:
            logger.warning(
                "relógio %s: %d marcações divergem das guardadas; valem as guardadas",
                source_id,
                outcome.conflicts,
            )
        return SyncResult(
            source_id=source_id,
            imported=outcome.imported,
            conflicts=outcome.conflicts,
            issues=tuple(
                LineIssueResult(issue.reason.value, issue.line_number, issue.sequence)
                for issue in batch.issues
            ),
            has_more=batch.has_more,
            covered_until=outcome.source.covered_until,
            last_synced_at=outcome.source.last_synced_at,
        )
