"""`GET /hub/overview` sobre o use case real e os fakes, sem banco."""

from collections.abc import Callable, Iterator
from datetime import date
from http import HTTPStatus

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from httpx import Response

from restaurant_hub.features.hub.adapters.inbound.http import router as router_module
from restaurant_hub.features.hub.adapters.inbound.http.dependencies import get_access_guard
from restaurant_hub.features.hub.adapters.inbound.http.error_handlers import (
    HUB_ERROR_STATUS,
    error_code,
    register_hub_error_handlers,
    resolve_status,
)
from restaurant_hub.features.hub.domain.exceptions.errors import HubError
from restaurant_hub.features.hub.domain.value_objects.facts import DemandedSlots, UnitStaffing
from tests.fakes.features.hub.in_memory_access_guard import (
    FakeAuthenticationRejected,
    FakeAuthorizationRejected,
)
from tests.unit.features.hub.application.support import DAY, MANAUS, T1, World

pytestmark = pytest.mark.unit

_NEXT = date(2026, 12, 22)
_PERIOD = {"first_day": "2026-12-21", "last_day": "2026-12-22"}


def _refuse(status: HTTPStatus) -> Callable[[Request, Exception], JSONResponse]:
    def handler(_: Request, __: Exception) -> JSONResponse:
        return JSONResponse({}, status_code=status)

    return handler


@pytest.fixture
def world() -> World:
    return World()


@pytest.fixture
def client(world: World) -> Iterator[TestClient]:
    app = FastAPI()
    app.include_router(router_module.router)
    register_hub_error_handlers(app)
    app.add_exception_handler(FakeAuthenticationRejected, _refuse(HTTPStatus.UNAUTHORIZED))
    app.add_exception_handler(FakeAuthorizationRejected, _refuse(HTTPStatus.FORBIDDEN))
    use_case = world.use_case()
    app.dependency_overrides[get_access_guard] = lambda: world.guard
    app.dependency_overrides[router_module._get_get_hub_overview] = lambda: use_case
    with TestClient(app) as test_client:
        yield test_client


def _get(client: TestClient, who: str = "dona", **params: str) -> Response:
    response: Response = client.get(
        "/hub/overview",
        params={"unit_id": "general", **_PERIOD, **params},
        headers={"Authorization": f"Bearer {who}"},
    )
    return response


def test_a_resposta_inteira_da_unidade_geral(client: TestClient, world: World) -> None:
    world.schedule.staffing[(T1, MANAUS.unit_id)] = UnitStaffing(
        frozenset({_NEXT}), (DemandedSlots(_NEXT, 3, ()),)
    )

    response = _get(client)

    assert response.status_code == HTTPStatus.OK, response.text
    assert response.json() == {
        "first_day": "2026-12-21",
        "last_day": "2026-12-22",
        "units": [
            {
                "unit_id": "u2",
                "name": "Amazonas",
                "timezone": "America/Manaus",
                "days_without_schedule": 1,
                "has_clock": False,
                "covered_until": None,
                "last_sync_at": None,
            },
            {
                "unit_id": "u1",
                "name": "Centro",
                "timezone": "America/Sao_Paulo",
                "days_without_schedule": 1,
                "has_clock": True,
                "covered_until": "2026-12-28T12:00:00Z",
                "last_sync_at": "2026-12-28T12:01:00Z",
            },
        ],
        "coverage": [
            _coverage("2026-12-21", "u1", 2, 1),
            _coverage("2026-12-21", "u2", None, None),
            _coverage("2026-12-22", "u1", None, None),
            _coverage("2026-12-22", "u2", 3, 0),
        ],
        "hours": [
            {
                "unit_id": "u1",
                "employee_id": "ana",
                "display_name": "Ana",
                "on_demand": False,
                "contracted_minutes": 377,
                "scheduled_minutes": 420,
                "extra_period_minutes": 0,
                "worked_minutes": 425,
                "compared_minutes": 420,
                "unknown_shifts": 0,
                "unscheduled_minutes": None,
            }
        ],
        "on_demand": [
            _usage("2026-12-21", "u1", 420),
            _usage("2026-12-21", "u2", None),
            _usage("2026-12-22", "u1", None),
            _usage("2026-12-22", "u2", 0),
        ],
        "attendance": [
            {"unit_id": "u1", "operational_day": "2026-12-21", "status": "on_time", "count": 1}
        ],
    }


def _coverage(day: str, unit: str, demanded: int | None, filled: int | None) -> dict[str, object]:
    return {
        "operational_day": day,
        "unit_id": unit,
        "demanded_slots": demanded,
        "filled_slots": filled,
    }


def _usage(day: str, unit: str, fixed: int | None) -> dict[str, object]:
    rest = None if fixed is None else 0
    return {
        "operational_day": day,
        "unit_id": unit,
        "fixed_minutes": fixed,
        "extra_period_minutes": rest,
        "on_demand_minutes": rest,
    }


def test_a_unidade_pedida_vai_ao_guard_e_general_vai_sem_unidade(
    client: TestClient, world: World
) -> None:
    one = _get(client, unit_id="u1")
    everything = _get(client)

    assert [u["unit_id"] for u in one.json()["units"]] == ["u1"]
    assert [u["unit_id"] for u in everything.json()["units"]] == ["u2", "u1"]
    assert world.guard.calls == [
        "authenticate",
        "authorize(view_hub, u1)",
        "visible_units",
        "authenticate",
        "visible_units",
        "authorize(view_hub, u2)",
        "authorize(view_hub, u1)",
    ]


def test_autentica_valida_e_so_entao_autoriza(client: TestClient, world: World) -> None:
    anonymous = _get(client, "ninguem", unit_id=" ")
    blank = _get(client, unit_id=" ")
    foreign = _get(client, "gerente", unit_id="u2")

    assert anonymous.status_code == HTTPStatus.UNAUTHORIZED
    assert blank.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert blank.json() == {
        "detail": "identificador inválido: unidade",
        "type": "hub_error",
        "code": "invalid_identifier",
    }
    assert foreign.status_code == HTTPStatus.FORBIDDEN
    assert world.reads() == []


def test_periodo_invalido_diz_qual_erro_foi(client: TestClient) -> None:
    response = _get(client, last_day="2027-03-01")

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert response.json()["code"] == "invalid_hub_period"
    assert "42 dias" in response.json()["detail"]


@pytest.mark.parametrize("missing", ["unit_id", "first_day", "last_day"])
def test_os_tres_parametros_sao_obrigatorios(client: TestClient, missing: str) -> None:
    params = {"unit_id": "u1", **_PERIOD}
    del params[missing]

    response = client.get("/hub/overview", params=params, headers={"Authorization": "Bearer dona"})

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


def test_todo_erro_do_hub_e_422_e_a_raiz_nunca_e_500() -> None:
    assert {
        error_code(kind.__new__(kind)): status for kind, status in HUB_ERROR_STATUS.items()
    } == {
        "invalid_hub_period": 422,
        "invalid_identifier": 422,
    }
    assert resolve_status(HubError("x")) == 422  # noqa: PLR2004


def test_o_dia_do_teste_e_o_do_cenario() -> None:
    assert _PERIOD["first_day"] == DAY.isoformat()
