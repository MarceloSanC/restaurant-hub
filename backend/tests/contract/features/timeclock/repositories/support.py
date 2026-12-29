"""Dados comuns das leis dos repositórios de timeclock."""

from datetime import UTC, datetime, timedelta

from restaurant_hub.features.timeclock.application.ports.out.time_record_repository import (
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

T1, T2 = TenantId("t1"), TenantId("t2")
U1, U2 = UnitId("u1"), UnitId("u2")
NOON = datetime(2026, 12, 21, 12, tzinfo=UTC)


def after(minutes: int) -> datetime:
    return NOON + timedelta(minutes=minutes)


def source(  # noqa: PLR0913 — os campos da fonte, todos com default
    source_id: str = "clock-1",
    *,
    tenant: TenantId = T1,
    unit: UnitId = U1,
    last: int | None = None,
    covered: datetime | None = None,
    synced: datetime = NOON,
) -> StoredClockSource:
    return StoredClockSource(tenant, unit, ClockSourceId(source_id), last, covered, synced)


def batch(of: StoredClockSource, *punches: tuple[int, int, str]) -> TimeRecordImport:
    """Marcações `(NSR, minutos depois do meio-dia, referência)` daquela fonte."""
    return TimeRecordImport(
        of,
        tuple(
            TimeRecord(of.tenant_id, of.source_id, sequence, after(minutes), PersonRef(ref))
            for sequence, minutes, ref in punches
        ),
    )
