"""Port de saída: as marcações cruas de um relógio de ponto (Stage 7.3, ADR 7.1.0001).

Neutro de fornecedor: não cita marca, não diz entrada ou saída e nunca entrega CPF. A
pessoa chega como `person_ref`, um código opaco e estável dentro do restaurante.

**Leis** (suíte `tests/contract/features/timeclock/test_time_record_source_laws.py`):

- **L-TR1 — cursor.** `fetch_after(source, after)` devolve só marcações de `sequence`
  maior que `after`, em ordem de `sequence`, uma por `sequence`; `after=None` é o começo.
  Reler do mesmo ponto devolve as mesmas marcações.
- **L-TR2 — retomada.** Chamar de novo com `last_sequence` enquanto `has_more` percorre a
  fonte inteira, sem perder nem repetir. `last_sequence` nunca recua: sem nada novo, é o
  próprio `after`.
- **L-TR3 — linha com problema.** Não derruba o lote e não some: vira um `LineIssue`. O
  cursor só passa dela quando uma linha confiável vem depois; no fim do arquivo ela é
  relida, e relatada de novo, na próxima leitura.
- **L-TR4 — cobertura.** `covered_until` só vem preenchido quando a leitura chegou ao fim
  da fonte **e** ela informou até quando os relógios se comunicaram. `None` é "não se
  sabe", nunca "agora": é dele que depende dizer que alguém faltou.
- **L-TR5 — restaurante.** A fonte é resolvida pelo par (restaurante, fonte). Sem
  configuração própria, recusa; nunca atende com a de outro.
- **L-TR6 — pessoa.** `person_ref` de `list_people` é o mesmo das marcações dela.

Só lê: nada é gravado na fonte.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from restaurant_hub.shared.application.errors import ApplicationError


@dataclass(frozen=True)
class ClockSourceRef:
    """O endereço de uma fonte e o fuso IANA da unidade que ela atende."""

    tenant_id: str
    source_id: str
    timezone: str


@dataclass(frozen=True)
class RawTimeRecord:
    """Uma marcação: o número sequencial na fonte, o instante e de quem é.

    `punched_at` tem fuso e é de minuto inteiro. `person_ref` continua sendo dado pessoal
    e por isso fica fora do `repr`.
    """

    sequence: int
    punched_at: datetime
    person_ref: str = field(repr=False)


class LineIssueReason(StrEnum):
    """Por que uma linha, ou o arquivo, não pôde ser aceito por inteiro."""

    # A linha fica fora de `records`.
    MALFORMED = "malformed"
    CHECKSUM_MISMATCH = "checksum_mismatch"
    UNKNOWN_RECORD_TYPE = "unknown_record_type"
    MISSING_PERSON = "missing_person"
    SEQUENCE_CONFLICT = "sequence_conflict"
    # Aviso sobre o arquivo: as marcações lidas continuam em `records`.
    INTEGRITY_NOT_CONFIRMED = "integrity_not_confirmed"
    INCOMPLETE_FILE = "incomplete_file"


@dataclass(frozen=True)
class LineIssue:
    """Um problema de leitura, sem nenhum conteúdo da linha.

    `line_number` conta a partir de 1 no arquivo recebido e é `None` quando o problema é
    do arquivo; `sequence` é `None` quando não deu para lê-lo.
    """

    reason: LineIssueReason
    line_number: int | None = None
    sequence: int | None = None


@dataclass(frozen=True)
class TimeRecordBatch:
    """O que uma leitura trouxe e de onde a próxima continua."""

    records: tuple[RawTimeRecord, ...]
    issues: tuple[LineIssue, ...]
    last_sequence: int | None
    has_more: bool
    covered_until: datetime | None


@dataclass(frozen=True)
class ClockPerson:
    """Uma pessoa cadastrada no relógio, mostrada para vincular e nunca gravada.

    `person_ref` é `None` quando a fonte não tem o documento dela: aparece na lista, mas
    não há como ligá-la às marcações.
    """

    person_ref: str | None = field(repr=False)
    name: str = field(repr=False)
    registration: str | None = field(repr=False)


class TimeRecordSourceError(ApplicationError):
    """A fonte de marcações não pôde ser lida.

    A mensagem nunca traz credencial, documento nem conteúdo recebido.
    """


class TimeRecordSourceUnavailableError(TimeRecordSourceError):
    """A fonte não respondeu a tempo ou falhou do lado dela. Tentar mais tarde pode bastar."""


class TimeRecordSourceCredentialsRefusedError(TimeRecordSourceError):
    """A credencial não foi aceita, ou não alcança o que se pediu. Alguém precisa corrigi-la."""


class TimeRecordSourceUnexpectedAnswerError(TimeRecordSourceError):
    """A fonte respondeu, mas não com o que o contrato dela promete."""


class TimeRecordSourceNotConfiguredError(TimeRecordSourceError):
    """O restaurante não tem esta fonte configurada (L-TR5)."""


class TimeRecordSource(Protocol):
    """De onde vêm as marcações e as pessoas de um relógio."""

    def fetch_after(self, source: ClockSourceRef, after: int | None) -> TimeRecordBatch:
        """As marcações depois de `after` (L-TR1 a L-TR5)."""
        ...

    def list_people(self, source: ClockSourceRef) -> tuple[ClockPerson, ...]:
        """As pessoas que a fonte conhece (L-TR5, L-TR6)."""
        ...
