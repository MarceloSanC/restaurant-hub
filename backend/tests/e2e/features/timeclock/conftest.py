"""Fixtures dos e2e de timeclock: o cenário de staff, um relógio e o servidor falso do RHiD.

O relógio vem da configuração do servidor, que precisa do id da unidade; por isso a app com ponto
é uma segunda, sobre o mesmo banco e o mesmo segredo de token, criada depois do cenário.
"""

from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass
from datetime import datetime

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import Engine

from restaurant_hub.composition import timeclock as timeclock_composition
from restaurant_hub.features.scheduling.adapters.out.postgres.schedule_repository import (
    PostgresScheduleRepository,
)
from restaurant_hub.features.scheduling.domain.value_objects.demand_quantity import (
    DemandQuantity,
)
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import (
    AssignmentId,
    EmployeeId,
    JobFunctionId,
    ShiftBandId,
    ShiftDemandId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.scheduling.domain.value_objects.time_range import TimeRange
from restaurant_hub.features.timeclock.adapters.out.controlid.rhid_client import RhidClient
from restaurant_hub.shared.infrastructure.config.settings import Settings
from restaurant_hub.shared.infrastructure.http.app import create_app
from tests.e2e.features.scheduling.conftest import criar_funcao, criar_funcionario
from tests.e2e.features.staff.conftest import (
    Cenario,
    admin_semeado,
    app_e2e,
    auth,
    caixa_de_entrada,
    cenario,
    client,
    settings_e2e,
)
from tests.fakes.features.timeclock import afd_builder as afd
from tests.fakes.features.timeclock.rhid_server import (
    EMAIL,
    EQUIPMENT_ID,
    PASSWORD,
    RhidState,
    rhid_server,
)
from tests.unit.features.scheduling.application.conftest import blank_change, schedule

__all__ = [
    "admin_semeado",
    "app_e2e",
    "caixa_de_entrada",
    "cenario",
    "client",
    "settings_e2e",
]

SOURCE = "clock-1"
DAY = "2026-11-02"
CPF_CARLA = "11122233344"


@dataclass(frozen=True)
class Ponto:
    """A unidade A com um relógio, e a Ana e a Carla escaladas das 16:00 às 00:00 de `DAY`."""

    client: AsyncClient
    base: Cenario
    rhid: RhidState
    ana: str
    carla: str
    bruno: str

    @property
    def unit(self) -> str:
        return self.base.unidade_a


@pytest.fixture
def rhid() -> Iterator[RhidState]:
    """A Ana trabalhou o turno, o Bruno marcou uma vez fora de escala e a Carla nunca marcou."""
    state = RhidState(
        lines=[
            afd.punch3(1, f"{DAY}T15:58", afd.CPF_ANA),
            afd.punch3(2, "2026-11-03T00:02", afd.CPF_ANA),
            afd.punch3(3, f"{DAY}T10:00", afd.CPF_BRUNO),
        ],
        people=[
            {
                "id": 1,
                "cpf": int(afd.CPF_ANA),
                "name": "Ana no Relógio",
                "registration": afd.CPF_ANA,
            },
            {"id": 2, "cpf": int(afd.CPF_BRUNO), "name": "Bruno", "registration": "0002"},
            {"id": 3, "cpf": int(CPF_CARLA), "name": "Carla", "registration": "0003"},
        ],
        devices=[{"id": EQUIPMENT_ID, "lastSyncDate": "2026-11-04T12:00:00-03:00"}],
    )
    with rhid_server(state):
        yield state


@pytest.fixture
async def ponto(  # noqa: PLR0913 — fixtures: a app sem ponto, o banco e o relógio
    client: AsyncClient,
    cenario: Cenario,
    settings_e2e: Settings,
    engine: Engine,
    rhid: RhidState,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[Ponto]:
    def local_client(*, timeout_seconds: float, attempts: int) -> RhidClient:
        return RhidClient(
            base_url=rhid.base_url,
            timeout_seconds=timeout_seconds,
            attempts=attempts,
            sleep=lambda _: None,
        )

    monkeypatch.setattr(timeclock_composition, "RhidClient", local_client)
    source = {
        "tenant_id": cenario.restaurante_id,
        "unit_id": cenario.unidade_a,
        "source_id": SOURCE,
        "name": "Entrada",
        "email": EMAIL,
        "password": PASSWORD,
        "equipment_id": EQUIPMENT_ID,
    }
    settings = Settings.model_validate(
        {
            **settings_e2e.model_dump(),
            "timeclock_sources": [source],
            "timeclock_person_key": "k" * 32,
        }
    )
    manager = auth(cenario.manager)
    unit = cenario.unidade_a
    cook = await criar_funcao(client, manager, [unit], "Cozinheiro")
    ana, carla, bruno = [
        await criar_funcionario(client, manager, unit, name, cook)
        for name in ("Ana", "Carla", "Bruno")
    ]
    band, demand = ShiftBandId("b1"), ShiftDemandId("d1")
    PostgresScheduleRepository(engine).add(
        schedule(tenant=TenantId(cenario.restaurante_id), unit=UnitId(unit))
        .enable_band(
            band, TimeRange(datetime(2026, 11, 2, 16), datetime(2026, 11, 3), break_minutes=60)
        )
        .declare_demand(demand, band, JobFunctionId(cook), DemandQuantity(2))
        .assign(AssignmentId("a1"), demand, EmployeeId(ana))
        .assign(AssignmentId("a2"), demand, EmployeeId(carla)),
        blank_change(),
    )
    async with AsyncClient(
        transport=ASGITransport(app=create_app(settings)), base_url="http://testserver"
    ) as with_clock:
        yield Ponto(with_clock, cenario, rhid, ana, carla, bruno)
