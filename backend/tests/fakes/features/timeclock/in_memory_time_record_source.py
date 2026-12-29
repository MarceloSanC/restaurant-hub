"""Fake de `TimeRecordSource` em memória (Stage 7.3).

Cumpre as leis L-TR1 a L-TR6 (`tests/contract/features/timeclock/`). Serve às Stages 7.4 e
7.5 enquanto o adapter real não está ligado.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from restaurant_hub.features.timeclock.application.errors import (
    TimeRecordSourceError,
    TimeRecordSourceNotConfiguredError,
    TimeRecordSourceUnexpectedAnswerError,
)
from restaurant_hub.features.timeclock.application.ports.out.time_record_source import (
    ClockPerson,
    ClockSourceRef,
    LineIssue,
    RawTimeRecord,
    TimeRecordBatch,
)


@dataclass(frozen=True)
class OtherEntry:
    """Registro confiável que não é marcação: só faz o cursor andar."""

    sequence: int


Entry = RawTimeRecord | LineIssue | OtherEntry


class InMemoryTimeRecordSource:
    """As fontes registradas por `add_source`, lidas em páginas de `page_size` entradas."""

    def __init__(self, page_size: int = 50_000) -> None:
        self._page_size = page_size
        self._entries: dict[tuple[str, str], list[Entry]] = {}
        self._people: dict[tuple[str, str], tuple[ClockPerson, ...]] = {}
        self._covered: dict[tuple[str, str], datetime | None] = {}
        self._failures: dict[tuple[str, str], TimeRecordSourceError] = {}

    def add_source(
        self,
        source: ClockSourceRef,
        entries: Sequence[Entry] = (),
        people: Sequence[ClockPerson] = (),
        covered_until: datetime | None = None,
    ) -> None:
        """Registra a fonte. Todo `LineIssue` de `entries` precisa de `sequence`."""
        key = _key(source)
        self._entries[key] = sorted(entries, key=_sequence)
        self._people[key] = tuple(people)
        self._covered[key] = covered_until

    def fail_with(self, source: ClockSourceRef, error: TimeRecordSourceError | None) -> None:
        """Faz as próximas chamadas da fonte falharem; `None` a restaura."""
        if error is None:
            self._failures.pop(_key(source), None)
        else:
            self._failures[_key(source)] = error

    def fetch_after(self, source: ClockSourceRef, after: int | None) -> TimeRecordBatch:
        self._check(source)
        pending = [
            entry
            for entry in self._entries[_key(source)]
            if after is None or _sequence(entry) > after
        ]
        page = pending[: self._page_size]
        has_more = len(pending) > len(page)
        trusted = [_sequence(entry) for entry in page if not isinstance(entry, LineIssue)]
        if has_more and not trusted:
            raise TimeRecordSourceUnexpectedAnswerError("página sem nenhuma linha confiável")
        return TimeRecordBatch(
            records=tuple(entry for entry in page if isinstance(entry, RawTimeRecord)),
            issues=tuple(entry for entry in page if isinstance(entry, LineIssue)),
            last_sequence=trusted[-1] if trusted else after,
            has_more=has_more,
            covered_until=None if has_more else self._covered[_key(source)],
        )

    def list_people(self, source: ClockSourceRef) -> tuple[ClockPerson, ...]:
        self._check(source)
        return self._people[_key(source)]

    def _check(self, source: ClockSourceRef) -> None:
        if _key(source) not in self._entries:
            raise TimeRecordSourceNotConfiguredError("fonte não configurada")
        if failure := self._failures.get(_key(source)):
            raise failure


def _key(source: ClockSourceRef) -> tuple[str, str]:
    return source.tenant_id, source.source_id


def _sequence(entry: Entry) -> int:
    assert entry.sequence is not None, "o fake ordena por sequence"
    return entry.sequence
