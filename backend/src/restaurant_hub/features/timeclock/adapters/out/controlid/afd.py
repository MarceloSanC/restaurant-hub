"""Leitor do Arquivo Fonte de Dados (AFD) da Portaria MTP 671/2021, sem I/O.

Fonte: "Leiaute do Arquivo Fonte de Dados — AFD", versão 004, 31/07/2026 (gov.br). Lê as
marcações do tipo 3 (REP-C e REP-A) e do tipo 7 (REP-P). A versão 003 difere da 004 só no
número gravado no cabeçalho, segundo o parâmetro `versaoAfd` do Swagger do RHiD. O leiaute
da Portaria 1510 (sem fuso) não é lido: as linhas dele saem como `MALFORMED`.

**Integridade.**

- CRC-16 (tipos 1 a 5): o leiaute fixa o CRC-16/KERMIT para REP-A e REP-P e não diz qual é
  o do REP-C. O cabeçalho decide: se o CRC dele confere, o arquivo usa KERMIT, e a linha
  que não confere é recusada. Se nem o do cabeçalho confere, o algoritmo é desconhecido, e
  as linhas são aceitas com um aviso.
- Hash do tipo 7: conferido pelo encadeamento (`assumptions.chained_hash`); só avisa.
- Trailer: a contagem por tipo diz se o arquivo chegou inteiro.
- Assinatura digital: não é conferida. O texto fixo do REP-A e do REP-P aponta para um
  arquivo à parte; qualquer outra gera um aviso.

O resultado carrega o CPF, por isso não sai deste pacote, e ele fica fora do `repr`.
"""

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

from restaurant_hub.features.timeclock.adapters.out.controlid.assumptions import (
    AFD_ENCODING,
    chained_hash,
)
from restaurant_hub.features.timeclock.application.ports.out.time_record_source import (
    LineIssue,
    LineIssueReason,
)

_HEADER = "1"
_PUNCH_REP_C_A = "3"
_PUNCH_REP_P = "7"
_LAYOUT_VERSIONS = frozenset({"003", "004"})

# Tamanho da linha por tipo: a última posição da tabela de cada um no leiaute.
_LENGTHS = {"1": 302, "2": 331, "3": 50, "4": 73, "5": 118, "6": 36, "7": 137}
_WITH_CRC = frozenset("12345")
_CRC_SIZE = 4

_TYPE = 9
_PUNCHED_AT = slice(10, 34)
_DOCUMENT = slice(34, 46)
_SIGNED_FIELDS = slice(0, 73)  # campos 1 a 7 do tipo 7
_HASH = slice(73, 137)
_GENERATED_AT = slice(226, 250)
_LAYOUT_VERSION = slice(250, 253)

_HEADER_PREFIX = "0000000001"
_TRAILER = re.compile(r"999999999((?:[0-9]{9}){6})9")
_COUNTED_TYPES = "234567"  # a ordem dos contadores no trailer
_COUNTER_SIZE = 9
_DETACHED_SIGNATURE = "ASSINATURA_DIGITAL_EM_ARQUIVO_P7S"

_NUMBERED = re.compile(r"[0-9]{9}[0-9A-Za-z]")
_INSTANT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:00[+-][0-9]{4}")
_SHA256 = re.compile(r"[0-9A-Fa-f]{64}")
# MTE, "Perguntas e Respostas" sobre a Portaria 671, nº 50: zero à esquerda ou espaço à
# direita, ambos válidos.
_CPF_FIELD = re.compile(r"0([0-9]{11})|([0-9]{11}) ")
_BLANK_DOCUMENT = re.compile(r"[0 ]*")


@dataclass(frozen=True)
class AfdPunch:
    """Uma marcação como está no arquivo, com o CPF em claro."""

    sequence: int
    punched_at: datetime
    cpf: str = field(repr=False)


@dataclass(frozen=True)
class AfdFile:
    """O que se leu de um AFD.

    `last_sequence` é o maior NSR de uma linha confiável, de qualquer tipo: uma linha
    estragada pode ter o próprio NSR estragado, e avançar por ele perderia marcações.
    """

    recognized: bool
    punches: tuple[AfdPunch, ...]
    issues: tuple[LineIssue, ...]
    last_sequence: int | None
    line_count: int
    generated_at: datetime | None
    complete: bool


def _crc_table() -> tuple[int, ...]:
    table = []
    for byte in range(256):
        crc = byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
        table.append(crc)
    return tuple(table)


_CRC_TABLE = _crc_table()


def crc16_kermit(data: bytes) -> int:
    """CRC-16/KERMIT (CCITT-TRUE), o do leiaute: `123456789` dá `0x2189`."""
    crc = 0
    for byte in data:
        crc = (crc >> 8) ^ _CRC_TABLE[(crc ^ byte) & 0xFF]
    return crc


def _crc_matches(line: str) -> bool:
    expected = crc16_kermit(line[:-_CRC_SIZE].encode(AFD_ENCODING, "replace"))
    return line[-_CRC_SIZE:].upper() == f"{expected:04X}"


def _instant(text: str) -> datetime | None:
    if not _INSTANT.fullmatch(text):
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%dT%H:%M:%S%z")
    except ValueError:
        return None


def parse_afd(text: str) -> AfdFile:
    """Lê o arquivo inteiro. Nunca levanta por causa do conteúdo: o problema vira aviso."""
    return _AfdReader(text).read()


class _AfdReader:
    """O estado de uma leitura: o que já se aceitou e o que serve para conferir o resto."""

    def __init__(self, text: str) -> None:
        # `splitlines` quebraria também em caracteres de controle do ISO 8859-1.
        self._lines = re.split(r"\r\n|\r|\n", text)
        self._issues: list[LineIssue] = []
        self._accepted: dict[int, tuple[str, AfdPunch]] = {}
        self._types: Counter[str] = Counter()
        self._line_count = 0
        self._last_sequence: int | None = None
        self._generated_at: datetime | None = None
        self._header_seen = False
        self._crc_is_kermit = False
        self._crc_doubt_reported = False
        self._previous_hash: str | None = None
        self._hash_doubt_reported = False
        self._trailer_counts: tuple[int, ...] | None = None

    def read(self) -> AfdFile:
        # O cabeçalho vem antes de tudo: é ele que diz qual CRC o arquivo usa.
        numbered = list(enumerate(self._lines, 1))
        header = next((item for item in numbered if item[1].startswith(_HEADER_PREFIX)), None)
        if header is not None:
            self._read_header(*header)
            numbered.remove(header)
        for number, line in numbered:
            if line.strip():
                self._read_line(number, line)

        complete = self._trailer_counts == tuple(self._types[kind] for kind in _COUNTED_TYPES)
        if not complete:
            self._issues.append(LineIssue(LineIssueReason.INCOMPLETE_FILE))
        return AfdFile(
            recognized=self._header_seen or self._last_sequence is not None,
            punches=tuple(punch for _, (_, punch) in sorted(self._accepted.items())),
            issues=tuple(self._issues),
            last_sequence=self._last_sequence,
            line_count=self._line_count,
            generated_at=self._generated_at,
            complete=complete,
        )

    def _read_header(self, number: int, line: str) -> None:
        self._header_seen = True
        well_formed = len(line) == _LENGTHS[_HEADER] and line[_LAYOUT_VERSION] in _LAYOUT_VERSIONS
        generated_at = _instant(line[_GENERATED_AT]) if well_formed else None
        if generated_at is None:
            self._report(LineIssueReason.MALFORMED, number, None)
            return
        self._generated_at = generated_at
        self._crc_is_kermit = _crc_matches(line)
        if not self._crc_is_kermit:
            self._doubt_crc(number, None)

    def _read_line(self, number: int, line: str) -> None:
        trailer = _TRAILER.fullmatch(line)
        if trailer:
            counts = trailer.group(1)
            self._trailer_counts = tuple(
                int(counts[start : start + _COUNTER_SIZE])
                for start in range(0, len(counts), _COUNTER_SIZE)
            )
        elif line.rstrip() == _DETACHED_SIGNATURE:
            pass
        elif self._trailer_counts is not None and not _NUMBERED.match(line):
            self._report(LineIssueReason.INTEGRITY_NOT_CONFIRMED, number, None)
        else:
            self._read_record(number, line)

    def _read_record(self, number: int, line: str) -> None:
        self._line_count += 1
        previous_hash, self._previous_hash = self._previous_hash, None
        sequence = int(line[:_TYPE]) if _NUMBERED.match(line) else 0
        if not sequence:
            self._report(LineIssueReason.MALFORMED, number, None)
            return
        kind = line[_TYPE]
        self._types[kind] += 1
        if kind == _HEADER or kind not in _LENGTHS:
            self._report(LineIssueReason.UNKNOWN_RECORD_TYPE, number, sequence)
            return
        if len(line) != _LENGTHS[kind]:
            self._report(LineIssueReason.MALFORMED, number, sequence)
            return
        if kind in _WITH_CRC and not _crc_matches(line):
            if self._crc_is_kermit:
                self._report(LineIssueReason.CHECKSUM_MISMATCH, number, sequence)
                return
            self._doubt_crc(number, sequence)
        if kind == _PUNCH_REP_P:
            self._check_hash(number, line, sequence, previous_hash)
        elif previous_hash is not None:
            # Registro de outro tipo não tem hash: a cadeia segue do último tipo 7.
            self._previous_hash = previous_hash
        if kind in (_PUNCH_REP_C_A, _PUNCH_REP_P) and not self._read_punch(number, line, sequence):
            return
        self._last_sequence = max(self._last_sequence or 0, sequence)

    def _read_punch(self, number: int, line: str, sequence: int) -> bool:
        """Guarda a marcação. Devolve se a linha é confiável o bastante para o cursor."""
        punched_at = _instant(line[_PUNCHED_AT])
        cpf = _CPF_FIELD.fullmatch(line[_DOCUMENT])
        if _BLANK_DOCUMENT.fullmatch(line[_DOCUMENT]) and punched_at is not None:
            # Linha íntegra, mas de ninguém: juntar todas numa pessoa só seria pior.
            self._report(LineIssueReason.MISSING_PERSON, number, sequence)
            return True
        if punched_at is None or cpf is None:
            self._report(LineIssueReason.MALFORMED, number, sequence)
            return False
        punch = AfdPunch(sequence, punched_at, cpf.group(1) or cpf.group(2))
        kept_line, _ = self._accepted.setdefault(sequence, (line, punch))
        if kept_line != line:
            self._report(LineIssueReason.SEQUENCE_CONFLICT, number, sequence)
        return True

    def _check_hash(self, number: int, line: str, sequence: int, previous: str | None) -> None:
        own = line[_HASH]
        self._previous_hash = own if _SHA256.fullmatch(own) else None
        confirmed = self._previous_hash is not None and (
            previous is None or own.lower() == chained_hash(line[_SIGNED_FIELDS], previous)
        )
        if not confirmed and not self._hash_doubt_reported:
            self._hash_doubt_reported = True
            self._report(LineIssueReason.INTEGRITY_NOT_CONFIRMED, number, sequence)

    def _doubt_crc(self, number: int, sequence: int | None) -> None:
        """Um aviso por arquivo: com o algoritmo desconhecido, toda linha falharia."""
        if not self._crc_doubt_reported:
            self._crc_doubt_reported = True
            self._report(LineIssueReason.INTEGRITY_NOT_CONFIRMED, number, sequence)

    def _report(self, reason: LineIssueReason, number: int, sequence: int | None) -> None:
        self._issues.append(LineIssue(reason, number, sequence))
