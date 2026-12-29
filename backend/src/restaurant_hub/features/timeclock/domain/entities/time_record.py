"""Entidade TimeRecord — uma marcação do relógio, imutável.

Não diz se é entrada ou saída: o arquivo não traz direção, e quem decide é o pareamento
(`attendance.md` §3.1 e §4).
"""

import re
from dataclasses import dataclass
from datetime import datetime

from restaurant_hub.features.timeclock.domain.exceptions.errors import (
    InvalidIdentifierError,
    InvalidTimeRecordError,
)
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    ClockSourceId,
    PersonRef,
    TenantId,
)

_CPF = re.compile(r"[0-9]{11}")


@dataclass(frozen=True)
class TimeRecord:
    """Marcação lida de uma fonte. Identidade: `key`, a fonte e o NSR.

    Attributes:
        tenant_id: o restaurante dono da fonte.
        source_id: a fonte de onde veio.
        sequence: o NSR, número que o relógio deu ao registro; `> 0`.
        punched_at: instante absoluto (com fuso), de minuto inteiro.
        person_ref: código opaco da pessoa no relógio.
    """

    tenant_id: TenantId
    source_id: ClockSourceId
    sequence: int
    punched_at: datetime
    person_ref: PersonRef

    def __post_init__(self) -> None:
        if not self.tenant_id.strip():
            raise InvalidIdentifierError("restaurante")
        if not self.source_id.strip():
            raise InvalidIdentifierError("fonte de marcações")
        if not self.person_ref.strip():
            raise InvalidIdentifierError("pessoa no relógio")
        # Onze dígitos são um CPF em claro. Recusar aqui, sem citar o valor, impede que ele
        # chegue ao banco ou ao texto de um erro do driver (ADR 7.1.0001 §Decision 6).
        if _CPF.fullmatch(self.person_ref):
            raise InvalidTimeRecordError("pessoa no relógio não pode ser um documento")
        if self.sequence <= 0:
            raise InvalidTimeRecordError("NSR deve ser maior que zero")
        if self.punched_at.utcoffset() is None:
            raise InvalidTimeRecordError("instante deve ter fuso")
        if self.punched_at.second != 0 or self.punched_at.microsecond != 0:
            raise InvalidTimeRecordError("instante deve ser de minuto inteiro")

    @property
    def key(self) -> tuple[ClockSourceId, int]:
        """Chave de unicidade: reimportar o mesmo registro não cria outro."""
        return (self.source_id, self.sequence)
