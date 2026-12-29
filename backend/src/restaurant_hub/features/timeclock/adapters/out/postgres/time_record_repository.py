"""Adapter Postgres de `TimeRecordRepository` — L-RR1 a L-RR7 (ADR 7.4.0001).

**Importar é uma transação com a linha da fonte travada** (`SELECT ... FOR UPDATE`). A linha
nasce antes, com `ON CONFLICT DO NOTHING`, para haver o que travar já na primeira sincronização;
em `READ COMMITTED`, a leitura seguinte ao lock vê o que a importação anterior comitou. O lock é
por fonte, então unidades diferentes não fazem fila.

A chamada à fonte externa **não** acontece aqui: nenhum lock espera a rede.
"""

from datetime import datetime

from sqlalchemy import Connection, Engine, Row, func, select, update
from sqlalchemy.dialects.postgresql import insert

from restaurant_hub.features.timeclock.adapters.out.postgres.tables import (
    clock_sources,
    time_records,
)
from restaurant_hub.features.timeclock.application.errors import ClockSourceUnitMismatchError
from restaurant_hub.features.timeclock.application.ports.out.time_record_repository import (
    ImportOutcome,
    StoredClockSource,
    TimeRecordImport,
)
from restaurant_hub.features.timeclock.domain.entities.time_record import TimeRecord
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    ClockSourceId,
    PersonRef,
    TenantId,
    UnitId,
)


class PostgresTimeRecordRepository:
    """Implementação PostgreSQL do port `TimeRecordRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    # ---- escrita ----------------------------------------------------------

    def import_records(self, batch: TimeRecordImport) -> ImportOutcome:
        """L-RR1 a L-RR5."""
        source = batch.source
        with self._engine.begin() as connection:
            self._lock_source(connection, source)
            stored = self._stored(connection, batch)
            fresh = [record for record in batch.records if record.sequence not in stored]
            if fresh:
                connection.execute(time_records.insert(), [_record_row(r) for r in fresh])
            row = connection.execute(
                update(clock_sources)
                .where(
                    clock_sources.c.tenant_id == source.tenant_id,
                    clock_sources.c.id == source.source_id,
                )
                .values(
                    # `GREATEST` do Postgres ignora nulo: um lote sem o dado não apaga o guardado.
                    last_sequence=func.greatest(
                        clock_sources.c.last_sequence, source.last_sequence
                    ),
                    covered_until=func.greatest(
                        clock_sources.c.covered_until, source.covered_until
                    ),
                    last_synced_at=source.last_synced_at,
                )
                .returning(clock_sources)
            ).one()
        return ImportOutcome(
            source=_source(row),
            imported=len(fresh),
            conflicts=sum(
                stored[record.sequence] != (record.punched_at, record.person_ref)
                for record in batch.records
                if record.sequence in stored
            ),
        )

    @staticmethod
    def _lock_source(connection: Connection, source: StoredClockSource) -> None:
        connection.execute(
            insert(clock_sources)
            .values(
                tenant_id=source.tenant_id,
                id=source.source_id,
                unit_id=source.unit_id,
                last_synced_at=source.last_synced_at,
            )
            .on_conflict_do_nothing()
        )
        unit_id = connection.execute(
            select(clock_sources.c.unit_id)
            .where(
                clock_sources.c.tenant_id == source.tenant_id,
                clock_sources.c.id == source.source_id,
            )
            .with_for_update()
        ).scalar_one()
        if unit_id != source.unit_id:
            raise ClockSourceUnitMismatchError(source.source_id)

    @staticmethod
    def _stored(connection: Connection, batch: TimeRecordImport) -> dict[int, tuple[datetime, str]]:
        """O que já há na faixa de números do lote: em regra nada, porque o cursor passou."""
        if not batch.records:
            return {}
        sequences = [record.sequence for record in batch.records]
        rows = connection.execute(
            select(
                time_records.c.sequence, time_records.c.punched_at, time_records.c.person_ref
            ).where(
                time_records.c.tenant_id == batch.source.tenant_id,
                time_records.c.source_id == batch.source.source_id,
                time_records.c.sequence.between(min(sequences), max(sequences)),
            )
        )
        return {row.sequence: (row.punched_at, row.person_ref) for row in rows}

    # ---- leitura ----------------------------------------------------------

    def list_sources(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[StoredClockSource, ...]:
        """L-RR6."""
        with self._engine.connect() as connection:
            rows = connection.execute(
                select(clock_sources)
                .where(clock_sources.c.tenant_id == tenant_id, clock_sources.c.unit_id == unit_id)
                .order_by(clock_sources.c.id)
            ).all()
        return tuple(_source(row) for row in rows)

    def list_punches(
        self, tenant_id: TenantId, unit_id: UnitId, start: datetime, end: datetime
    ) -> tuple[TimeRecord, ...]:
        """L-RR6 e L-RR7."""
        with self._engine.connect() as connection:
            rows = connection.execute(
                select(time_records)
                .join(clock_sources, time_records.c.source_id == clock_sources.c.id)
                .where(
                    clock_sources.c.tenant_id == tenant_id,
                    clock_sources.c.unit_id == unit_id,
                    time_records.c.tenant_id == tenant_id,
                    time_records.c.punched_at >= start,
                    time_records.c.punched_at < end,
                )
                .order_by(
                    time_records.c.punched_at, time_records.c.source_id, time_records.c.sequence
                )
            ).all()
        return tuple(
            TimeRecord(
                tenant_id=TenantId(row.tenant_id),
                source_id=ClockSourceId(row.source_id),
                sequence=row.sequence,
                punched_at=row.punched_at,
                person_ref=PersonRef(row.person_ref),
            )
            for row in rows
        )

    def list_person_refs(self, tenant_id: TenantId, unit_id: UnitId) -> frozenset[PersonRef]:
        """L-RR6."""
        with self._engine.connect() as connection:
            rows = connection.execute(
                select(time_records.c.person_ref)
                .distinct()
                .join(clock_sources, time_records.c.source_id == clock_sources.c.id)
                .where(
                    clock_sources.c.tenant_id == tenant_id,
                    clock_sources.c.unit_id == unit_id,
                    time_records.c.tenant_id == tenant_id,
                )
            ).all()
        return frozenset(PersonRef(row.person_ref) for row in rows)


def _record_row(record: TimeRecord) -> dict[str, object]:
    return {
        "tenant_id": record.tenant_id,
        "source_id": record.source_id,
        "sequence": record.sequence,
        "punched_at": record.punched_at,
        "person_ref": record.person_ref,
    }


def _source(row: Row[tuple[object, ...]]) -> StoredClockSource:
    return StoredClockSource(
        tenant_id=TenantId(row.tenant_id),
        unit_id=UnitId(row.unit_id),
        source_id=ClockSourceId(row.id),
        last_sequence=row.last_sequence,
        covered_until=row.covered_until,
        last_synced_at=row.last_synced_at,
    )
