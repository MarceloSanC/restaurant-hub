"""O mesmo cenário no fake e no adapter do RHiD, para as leis de `TimeRecordSource`.

A fonte tem seis registros: 1 não é marcação, 2 e 3 são marcações, 4 está estragado, 5 é
uma marcação atrasada (horário anterior ao da 3) e 6 é marcação. O ramo `rhid` fala HTTP com
o servidor falso em loopback; nenhum dos dois toca a rede externa nem o banco.
"""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime

import pytest

from restaurant_hub.features.timeclock.adapters.out.controlid.rhid_client import (
    RhidClient,
    RhidCredentials,
)
from restaurant_hub.features.timeclock.adapters.out.controlid.rhid_time_record_source import (
    RhidSourceConfig,
    RhidTimeRecordSource,
)
from restaurant_hub.features.timeclock.application.errors import (
    TimeRecordSourceCredentialsRefusedError,
    TimeRecordSourceUnavailableError,
)
from restaurant_hub.features.timeclock.application.ports.out.time_record_source import (
    ClockPerson,
    ClockSourceRef,
    LineIssue,
    LineIssueReason,
    RawTimeRecord,
    TimeRecordSource,
)
from tests.fakes.features.timeclock import afd_builder as afd
from tests.fakes.features.timeclock.in_memory_time_record_source import (
    InMemoryTimeRecordSource,
    OtherEntry,
)
from tests.fakes.features.timeclock.rhid_server import (
    EMAIL,
    EQUIPMENT_ID,
    PASSWORD,
    RhidState,
    ScriptedAnswer,
    rhid_server,
)

IMPLEMENTATIONS = ("fake", "rhid")

SOURCE = ClockSourceRef("tenant-a", "clock-1", "America/Sao_Paulo")
REFUSED = ClockSourceRef("tenant-a", "clock-refused", "America/Sao_Paulo")


@dataclass(frozen=True)
class ClockWorld:
    """A implementação já semeada.

    `open_source(página)` a abre com aquele tamanho de página, e `unavailable` é uma cuja
    fonte não responde.
    """

    open_source: Callable[[int], TimeRecordSource]
    unavailable: TimeRecordSource
    source: ClockSourceRef = SOURCE
    refused: ClockSourceRef = REFUSED


def _at(text: str) -> datetime:
    return datetime.fromisoformat(f"{text}:00-03:00")


def _fake_world(page: int) -> TimeRecordSource:
    # O adapter relê o registro do cursor dentro da página; o fake, não.
    fake = InMemoryTimeRecordSource(page_size=page - 1)
    fake.add_source(
        SOURCE,
        entries=(
            OtherEntry(1),
            RawTimeRecord(2, _at("2026-12-20T15:58"), "ref-ana"),
            RawTimeRecord(3, _at("2026-12-20T18:00"), "ref-bruno"),
            LineIssue(LineIssueReason.CHECKSUM_MISMATCH, 5, 4),
            RawTimeRecord(5, _at("2026-12-19T23:00"), "ref-ana"),
            RawTimeRecord(6, _at("2026-12-21T00:02"), "ref-bruno"),
        ),
        people=(
            ClockPerson("ref-ana", "Ana", "0001"),
            ClockPerson("ref-bruno", "Bruno", "0002"),
            ClockPerson(None, "Sem Documento", None),
        ),
        covered_until=_at("2026-12-28T12:00"),
    )
    fake.add_source(REFUSED)
    fake.fail_with(REFUSED, TimeRecordSourceCredentialsRefusedError("recusada"))
    return fake


def _fake_down() -> TimeRecordSource:
    fake = InMemoryTimeRecordSource()
    fake.add_source(SOURCE)
    fake.fail_with(SOURCE, TimeRecordSourceUnavailableError("fora do ar"))
    return fake


def _rhid_state() -> RhidState:
    broken = afd.punch3(4, "2026-12-20T20:00")
    return RhidState(
        lines=[
            afd.employee5(1),
            afd.punch3(2, "2026-12-20T15:58", afd.CPF_ANA),
            afd.punch3(3, "2026-12-20T18:00", afd.CPF_BRUNO),
            broken[:-1] + ("0" if broken[-1] != "0" else "1"),
            afd.punch3(5, "2026-12-19T23:00", afd.CPF_ANA),
            afd.punch3(6, "2026-12-21T00:02", afd.CPF_BRUNO),
        ],
        people=[
            {"id": 1, "cpf": int(afd.CPF_ANA), "name": "Ana", "registration": "0001"},
            {"id": 2, "cpf": int(afd.CPF_BRUNO), "name": "Bruno", "registration": "0002"},
            {"id": 3, "cpf": None, "name": "Sem Documento", "registration": None},
        ],
        devices=[{"id": EQUIPMENT_ID, "lastSyncDate": "2026-12-28T12:00:00-03:00"}],
    )


@pytest.fixture(params=IMPLEMENTATIONS)
def world(request: pytest.FixtureRequest) -> Iterator[ClockWorld]:
    if request.param == "fake":
        yield ClockWorld(_fake_world, _fake_down())
        return
    with rhid_server(_rhid_state()) as up, rhid_server(RhidState()) as down:
        down.scripted["/login"] = [ScriptedAnswer(500) for _ in range(10)]
        yield ClockWorld(
            lambda page: _adapter(up.base_url, page),
            _adapter(down.base_url, 100),
        )


def _adapter(base_url: str, page: int) -> TimeRecordSource:
    configs = {
        SOURCE: RhidSourceConfig(RhidCredentials(EMAIL, PASSWORD), EQUIPMENT_ID),
        REFUSED: RhidSourceConfig(RhidCredentials(EMAIL, "outra"), EQUIPMENT_ID),
    }
    return RhidTimeRecordSource(
        client=RhidClient(base_url=base_url, timeout_seconds=5, sleep=lambda _: None),
        resolve_config=configs.get,
        person_key=b"k" * 32,
        page_limit=page,
    )
