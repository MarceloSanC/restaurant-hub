"""Fake in-memory de `TimeRecordRepository` (L-RR1 a L-RR7)."""

from datetime import datetime

from restaurant_hub.features.timeclock.application.errors import ClockSourceUnitMismatchError
from restaurant_hub.features.timeclock.application.ports.out.time_record_repository import (
    ImportOutcome,
    StoredClockSource,
    TimeRecordImport,
    TimeRecordRepository,
)
from restaurant_hub.features.timeclock.domain.entities.time_record import TimeRecord
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    PersonRef,
    TenantId,
    UnitId,
)


class InMemoryTimeRecordRepository:
    """As fontes por (restaurante, fonte) e as marcações por (restaurante, fonte, NSR)."""

    def __init__(self) -> None:
        self._sources: dict[tuple[str, str], StoredClockSource] = {}
        self._records: dict[tuple[str, str, int], TimeRecord] = {}

    def import_records(self, batch: TimeRecordImport) -> ImportOutcome:
        source = batch.source
        address = (source.tenant_id, source.source_id)
        known = self._sources.get(address)
        if known is not None and known.unit_id != source.unit_id:
            raise ClockSourceUnitMismatchError(source.source_id)
        imported = conflicts = 0
        for record in batch.records:
            stored = self._records.get((*address, record.sequence))
            if stored is None:
                self._records[(*address, record.sequence)] = record
                imported += 1
            elif stored != record:
                conflicts += 1
        advanced = StoredClockSource(
            tenant_id=source.tenant_id,
            unit_id=source.unit_id,
            source_id=source.source_id,
            last_sequence=_greatest(known.last_sequence if known else None, source.last_sequence),
            covered_until=_greatest(known.covered_until if known else None, source.covered_until),
            last_synced_at=source.last_synced_at,
        )
        self._sources[address] = advanced
        return ImportOutcome(advanced, imported, conflicts)

    def list_sources(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[StoredClockSource, ...]:
        return tuple(
            source
            for _, source in sorted(self._sources.items())
            if (source.tenant_id, source.unit_id) == (tenant_id, unit_id)
        )

    def list_punches(
        self, tenant_id: TenantId, unit_id: UnitId, start: datetime, end: datetime
    ) -> tuple[TimeRecord, ...]:
        found = [r for r in self._of_unit(tenant_id, unit_id) if start <= r.punched_at < end]
        return tuple(sorted(found, key=lambda r: (r.punched_at, r.source_id, r.sequence)))

    def list_person_refs(self, tenant_id: TenantId, unit_id: UnitId) -> frozenset[PersonRef]:
        return frozenset(record.person_ref for record in self._of_unit(tenant_id, unit_id))

    def _of_unit(self, tenant_id: TenantId, unit_id: UnitId) -> list[TimeRecord]:
        sources = {source.source_id for source in self.list_sources(tenant_id, unit_id)}
        return [
            record
            for record in self._records.values()
            if record.tenant_id == tenant_id and record.source_id in sources
        ]


def _greatest[T: (int, datetime)](stored: T | None, new: T | None) -> T | None:
    """O `GREATEST` do Postgres: nulo não conta."""
    if stored is None or new is None:
        return new if stored is None else stored
    return max(stored, new)


_conforms: TimeRecordRepository = InMemoryTimeRecordRepository()
