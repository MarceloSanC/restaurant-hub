"""Port de saída: as marcações guardadas e o cursor de cada fonte (Stage 7.4).

Não há método que altere ou apague marcação: ela é imutável (`attendance.md` §3.2).

**As leis** (suíte de contrato, contra o fake e o Postgres):

- **L-RR1 — reimportar não duplica.** A marcação é única por (restaurante, fonte, NSR), e
  `import_records` diz quantas eram novas.
- **L-RR2 — vale a primeira.** Conteúdo diferente com a mesma chave não substitui o guardado:
  é contado em `conflicts`.
- **L-RR3 — uma operação.** Marcações, cursor e cobertura entram juntos ou não entram; de duas
  importações simultâneas da mesma fonte, a segunda parte do que a primeira gravou.
- **L-RR4 — nada recua.** `last_sequence` e `covered_until` só avançam, e um lote sem um deles
  (`None`) deixa o guardado como estava. `last_synced_at` é o da última importação.
- **L-RR5 — uma fonte, uma unidade.** Fonte já guardada em outra unidade é
  `ClockSourceUnitMismatchError`, sem gravar nada.
- **L-RR6 — endereço.** As leituras são do par (restaurante, unidade), somadas todas as fontes
  que a unidade já teve: a troca de relógio não some com o passado.
- **L-RR7 — recorte.** `list_punches` traz `start <= punched_at < end`, em ordem de instante.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from restaurant_hub.features.timeclock.domain.entities.time_record import TimeRecord
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    ClockSourceId,
    PersonRef,
    TenantId,
    UnitId,
)


@dataclass(frozen=True)
class StoredClockSource:
    """O que se sabe de uma fonte que já foi sincronizada.

    Attributes:
        last_sequence: o NSR de onde a próxima leitura continua.
        covered_until: até quando as marcações já chegaram; `None` = **não se sabe**.
        last_synced_at: quando se leu a fonte pela última vez, sem relação com a cobertura.
    """

    tenant_id: TenantId
    unit_id: UnitId
    source_id: ClockSourceId
    last_sequence: int | None
    covered_until: datetime | None
    last_synced_at: datetime


@dataclass(frozen=True)
class TimeRecordImport:
    """Um lote a guardar. Todas as marcações são da fonte e do restaurante de `source`."""

    source: StoredClockSource
    records: tuple[TimeRecord, ...]


@dataclass(frozen=True)
class ImportOutcome:
    """O que a importação fez: a fonte como ficou, as novas e as que divergem do guardado."""

    source: StoredClockSource
    imported: int
    conflicts: int


class TimeRecordRepository(Protocol):
    """Persistência das marcações."""

    def import_records(self, batch: TimeRecordImport) -> ImportOutcome:
        """Guarda o lote e avança a fonte (L-RR1 a L-RR5).

        Raises:
            ClockSourceUnitMismatchError: a fonte já é de outra unidade.
        """
        ...

    def list_sources(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[StoredClockSource, ...]:
        """As fontes já sincronizadas da unidade (L-RR6)."""
        ...

    def list_punches(
        self, tenant_id: TenantId, unit_id: UnitId, start: datetime, end: datetime
    ) -> tuple[TimeRecord, ...]:
        """As marcações da unidade no intervalo (L-RR6, L-RR7)."""
        ...

    def list_person_refs(self, tenant_id: TenantId, unit_id: UnitId) -> frozenset[PersonRef]:
        """Quem já marcou o ponto na unidade (L-RR6)."""
        ...
