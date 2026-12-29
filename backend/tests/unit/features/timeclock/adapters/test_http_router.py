"""As rotas de timeclock sobre os use cases reais e os fakes, sem banco."""

from collections.abc import Callable, Iterator
from http import HTTPStatus
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from httpx import Response

from restaurant_hub.features.timeclock.adapters.inbound.http import router as router_module
from restaurant_hub.features.timeclock.adapters.inbound.http.dependencies import get_access_guard
from restaurant_hub.features.timeclock.adapters.inbound.http.error_handlers import (
    register_timeclock_error_handlers,
)
from restaurant_hub.features.timeclock.application.errors import (
    TimeRecordSourceCredentialsRefusedError,
    TimeRecordSourceError,
    TimeRecordSourceUnavailableError,
)
from restaurant_hub.features.timeclock.application.ports.out.time_record_source import (
    ClockPerson,
    ClockSourceRef,
    LineIssue,
    LineIssueReason,
)
from tests.fakes.features.timeclock.in_memory_access_guard import (
    FakeAuthenticationRejected,
    FakeAuthorizationRejected,
)
from tests.unit.features.timeclock.application.support import (
    ANA,
    CLOCK,
    REF_ANA,
    REF_BRUNO,
    SAO_PAULO,
    T1,
    U1,
    World,
    punch,
)

pytestmark = pytest.mark.unit

_AUTH = {"Authorization": "Bearer gerente"}
_DAY = {"first_day": "2026-12-21", "last_day": "2026-12-21"}
_SYNC = "/units/u1/time-records/sync"
_LINK = "/units/u1/employees/ana/clock-link"
_ATTENDANCE_CALLS = [
    "authorize(manage_attendance,None,u1)",
    "authorize(manage_attendance,t1,u1)",
]
_STAFF_CALLS = ["authorize(manage_staff,None,u1)", "authorize(manage_staff,t1,u1)"]
_TENANT_CALLS = ["authorize_tenant(manage_tenant,None)", "authorize_tenant(manage_tenant,t1)"]

# (método, caminho, corpo, status, chamadas ao guard) — a da rota sem tenant, a do use case com.
_ROUTES: dict[str, tuple[str, str, Any, HTTPStatus, list[str]]] = {
    "sync_time_records": (
        "POST",
        _SYNC,
        {"source_id": CLOCK},
        HTTPStatus.OK,
        _ATTENDANCE_CALLS,
    ),
    "get_attendance": (
        "GET",
        "/units/u1/attendance?first_day=2026-12-21&last_day=2026-12-21",
        None,
        HTTPStatus.OK,
        _ATTENDANCE_CALLS,
    ),
    "list_clock_people": (
        "GET",
        "/units/u1/clock-people",
        None,
        HTTPStatus.OK,
        _STAFF_CALLS,
    ),
    "link_clock_person": (
        "POST",
        _LINK,
        {"person_ref": REF_ANA},
        HTTPStatus.NO_CONTENT,
        _STAFF_CALLS,
    ),
    "unlink_clock_person": ("DELETE", _LINK, None, HTTPStatus.NO_CONTENT, _STAFF_CALLS),
    "get_tolerances": ("GET", "/timeclock-settings", None, HTTPStatus.OK, _TENANT_CALLS),
    "update_tolerances": (
        "PUT",
        "/timeclock-settings",
        {"late_tolerance_minutes": 10, "early_leave_tolerance_minutes": 0},
        HTTPStatus.OK,
        _TENANT_CALLS,
    ),
}


@pytest.fixture
def world() -> World:
    """Ana trabalhou das 16:20 às 00:03; Bruno marcou uma vez; Carla nunca marcou."""
    world = World()
    world.fill(
        punch(1, "2026-12-21T16:20"),
        punch(2, "2026-12-22T00:03"),
        punch(3, "2026-12-21T10:00", REF_BRUNO),
        LineIssue(LineIssueReason.MALFORMED, 4, 4),
        LineIssue(LineIssueReason.MALFORMED, 5, 5),
        people=(
            ClockPerson(REF_ANA, "Ana", "0001"),
            ClockPerson(REF_BRUNO, "Bruno", "0002"),
            ClockPerson("ref-carla", "Carla", "0003"),
            ClockPerson(None, "Sem Documento", None),
        ),
    )
    return world


def _provides(use_case: object) -> Callable[[], object]:
    return lambda: use_case


@pytest.fixture
def client(world: World) -> Iterator[TestClient]:
    app = FastAPI()
    app.include_router(router_module.router)
    register_timeclock_error_handlers(app)
    app.dependency_overrides[get_access_guard] = lambda: world.guard
    for name, use_case in world.use_cases().items():
        provider = getattr(router_module, f"_get_{name}")
        app.dependency_overrides[provider] = _provides(use_case)
    with TestClient(app) as test_client:
        yield test_client


def _sync(client: TestClient) -> Response:
    response: Response = client.post(_SYNC, json={"source_id": CLOCK}, headers=_AUTH)
    return response


def _link(client: TestClient, employee: str, ref: str, **more: Any) -> Response:  # noqa: ANN401
    response: Response = client.post(
        f"/units/u1/employees/{employee}/clock-link",
        json={"person_ref": ref, **more},
        headers=_AUTH,
    )
    return response


def _attendance(client: TestClient, **params: str) -> Any:  # noqa: ANN401
    response = client.get("/units/u1/attendance", params={**_DAY, **params}, headers=_AUTH)
    assert response.status_code == HTTPStatus.OK, response.text
    return response.json()


def test_a_tabela_cobre_o_router_inteiro() -> None:
    routes = {r.name for r in router_module.router.routes if isinstance(r, APIRoute)}

    assert routes == set(_ROUTES)


@pytest.mark.parametrize("name", sorted(_ROUTES))
def test_a_rota_autoriza_o_alvo_do_path_e_o_use_case_de_novo(
    client: TestClient, world: World, name: str
) -> None:
    method, path, body, status, calls = _ROUTES[name]
    if name in {"link_clock_person", "unlink_clock_person"}:
        _sync(client)
    if name == "unlink_clock_person":
        _link(client, ANA, REF_ANA)
    world.guard.calls.clear()

    response = client.request(method, path, json=body, headers=_AUTH)

    assert response.status_code == status, response.text
    assert world.guard.calls == ["authenticate", *calls]


@pytest.mark.parametrize("name", sorted(_ROUTES))
def test_sem_credencial_ou_sem_permissao_a_recusa_sobe_e_nada_e_gravado(
    client: TestClient, world: World, name: str
) -> None:
    method, path, body, _, calls = _ROUTES[name]
    world.guard.grants.clear()
    world.guard.tenant_grants.clear()

    with pytest.raises(FakeAuthenticationRejected):
        client.request(method, path, json=body)
    with pytest.raises(FakeAuthorizationRejected):
        client.request(method, path, json=body, headers=_AUTH)

    assert world.guard.calls == ["authenticate", "authenticate", calls[0]]
    assert world.records.list_sources(T1, U1) == ()
    assert world.links.list_links(T1, U1) == ()
    assert world.config.find_tolerances(T1) is None


def test_sincronizar_conta_as_linhas_com_problema_por_motivo(client: TestClient) -> None:
    assert _sync(client).json() == {
        "source_id": CLOCK,
        "imported_records": 3,
        "conflicts": 0,
        "issues": [{"reason": "malformed", "count": 2}],
        "has_more": False,
        "covered_until": "2026-12-28T12:00:00Z",
        "last_sync_at": "2026-12-28T12:00:00Z",
    }


def test_o_relatorio_inteiro(client: TestClient) -> None:
    _sync(client)
    _link(client, ANA, REF_ANA)

    assert _attendance(client) == {
        "first_day": "2026-12-21",
        "last_day": "2026-12-21",
        "covered_until": "2026-12-28T12:00:00Z",
        "last_sync_at": "2026-12-28T12:00:00Z",
        "tolerances": {"late_tolerance_minutes": 5, "early_leave_tolerance_minutes": 5},
        "sources": [
            {
                "source_id": CLOCK,
                "name": "Entrada",
                "last_sync_at": "2026-12-28T12:00:00Z",
                "covered_until": "2026-12-28T12:00:00Z",
            }
        ],
        "unidentified": {"people": 1, "punches": 1},
        "rows": [
            {
                "assignment_id": "a1",
                "job_function_id": "cook",
                "employee_id": "ana",
                "display_name": "Ana",
                "linked": True,
                "operational_day": "2026-12-21",
                "status": "late",
                "planned_start": "2026-12-21T16:00:00",
                "planned_end": "2026-12-22T00:00:00",
                "planned_minutes": 480,
                "actual_in": "2026-12-21T16:20:00",
                "actual_in_inferred": False,
                "actual_out": "2026-12-22T00:03:00",
                "actual_out_inferred": False,
                "worked_minutes": 463,
                "late_minutes": 20,
                "early_leave_minutes": 0,
            }
        ],
    }


def test_fora_de_escala_sai_sem_previsto_e_com_horas_desconhecidas(client: TestClient) -> None:
    _sync(client)
    _link(client, "bruno", REF_BRUNO)

    (row,) = _attendance(client, employee_id="bruno")["rows"]

    assert (row["status"], row["assignment_id"], row["planned_start"]) == (
        "unscheduled",
        None,
        None,
    )
    assert (row["planned_minutes"], row["worked_minutes"]) == (0, None)
    assert (row["actual_in"], row["actual_out"]) == ("2026-12-21T10:00:00", None)


def test_cobertura_desconhecida_sai_nula_e_nenhuma_linha_e_falta(
    client: TestClient, world: World
) -> None:
    """O relógio foi lido, a Ana está ligada e não marcou: ainda assim não se diz que faltou."""
    world.fill(punch(1, "2026-12-19T16:00"), covered_until=None)
    synced = _sync(client).json()
    _link(client, ANA, REF_ANA)

    report = _attendance(client)

    assert synced["covered_until"] is None
    assert report["covered_until"] is None
    assert report["last_sync_at"] is not None
    assert [(r["status"], r["linked"], r["worked_minutes"]) for r in report["rows"]] == [
        ("pending", True, None)
    ]


def test_unidade_nunca_sincronizada_diz_que_nao_sabe(client: TestClient) -> None:
    report = _attendance(client)

    assert (report["covered_until"], report["last_sync_at"]) == (None, None)
    assert [r["status"] for r in report["rows"]] == ["pending"]


def test_a_ultima_sincronizacao_e_a_mais_recente_entre_os_relogios(
    client: TestClient, world: World
) -> None:
    world.catalog.add_source(T1, U1, "clock-2", "Cozinha")
    world.fill(source="clock-2")
    _sync(client)

    report = _attendance(client)

    assert report["last_sync_at"] == "2026-12-28T12:00:00Z"
    assert [s["last_sync_at"] for s in report["sources"]] == ["2026-12-28T12:00:00Z", None]
    assert report["covered_until"] is None


def test_as_pessoas_do_relogio_e_o_vinculo(client: TestClient) -> None:
    _sync(client)
    assert _link(client, ANA, REF_ANA).status_code == HTTPStatus.NO_CONTENT
    assert _link(client, ANA, REF_ANA).status_code == HTTPStatus.NO_CONTENT

    listed = client.get("/units/u1/clock-people", headers=_AUTH).json()
    everyone = client.get(
        "/units/u1/clock-people", params={"include_never_punched": True}, headers=_AUTH
    ).json()

    assert listed == {
        "people": [
            {
                "person_ref": REF_ANA,
                "name": "Ana",
                "registration": "0001",
                "employee_id": "ana",
                "has_punched": True,
            },
            {
                "person_ref": REF_BRUNO,
                "name": "Bruno",
                "registration": "0002",
                "employee_id": None,
                "has_punched": True,
            },
        ],
        "without_document": 1,
    }
    assert [(p["name"], p["has_punched"]) for p in everyone["people"]] == [
        ("Ana", True),
        ("Bruno", True),
        ("Carla", False),
    ]


def test_quem_nunca_marcou_so_e_ligado_a_pedido_e_pelo_dono(
    client: TestClient, world: World
) -> None:
    refused = _link(client, ANA, "ref-carla")
    accepted = _link(client, ANA, "ref-carla", before_first_punch=True)
    world.guard.tenant_grants.clear()

    assert (refused.status_code, refused.json()["code"]) == (404, "clock_person_not_found")
    assert accepted.status_code == HTTPStatus.NO_CONTENT
    with pytest.raises(FakeAuthorizationRejected):
        _link(client, "bruno", "ref-carla", before_first_punch=True)
    with pytest.raises(FakeAuthorizationRejected):
        client.get("/units/u1/clock-people", params={"include_never_punched": True}, headers=_AUTH)


def test_as_recusas_do_vinculo(client: TestClient) -> None:
    _sync(client)
    _link(client, ANA, REF_ANA)

    refusals = [
        _link(client, "bruno", REF_ANA),
        _link(client, ANA, REF_BRUNO),
        _link(client, "ninguem", REF_BRUNO),
        client.delete("/units/u1/employees/bruno/clock-link", headers=_AUTH),
    ]

    assert [(r.status_code, r.json()["code"]) for r in refusals] == [
        (409, "clock_person_already_linked"),
        (409, "employee_already_linked"),
        (404, "linked_employee_not_found"),
        (404, "clock_person_link_not_found"),
    ]
    assert not any(ref in r.text for r in refusals for ref in (REF_ANA, REF_BRUNO))


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (
            TimeRecordSourceUnavailableError("fora do ar"),
            503,
            "time_record_source_unavailable",
        ),
        (
            TimeRecordSourceCredentialsRefusedError("recusada"),
            502,
            "time_record_source_credentials_refused",
        ),
    ],
)
def test_falha_do_relogio_tem_codigo_proprio_e_o_relatorio_continua(
    client: TestClient, world: World, error: TimeRecordSourceError, status: int, code: str
) -> None:
    world.source.fail_with(ClockSourceRef(T1, CLOCK, SAO_PAULO), error)

    failures = [_sync(client), client.get("/units/u1/clock-people", headers=_AUTH)]

    assert [(r.status_code, r.json()["code"]) for r in failures] == [(status, code)] * 2
    assert _attendance(client)["sources"][0]["last_sync_at"] is None


def test_relogio_que_a_unidade_nao_tem_e_404(client: TestClient) -> None:
    response = client.post(_SYNC, json={"source_id": "outro"}, headers=_AUTH)

    assert (response.status_code, response.json()["code"]) == (
        404,
        "time_record_source_not_configured",
    )


@pytest.mark.parametrize(
    ("first", "last"),
    [
        ("2026-12-22", "2026-12-21"),
        ("2026-12-01", "2027-01-12"),
        ("0001-01-01", "0001-01-01"),
        ("9999-12-31", "9999-12-31"),
    ],
)
def test_periodo_invertido_longo_ou_extremo_e_422(
    client: TestClient, first: str, last: str
) -> None:
    response = client.get(
        "/units/u1/attendance", params={"first_day": first, "last_day": last}, headers=_AUTH
    )

    assert (response.status_code, response.json()["code"]) == (422, "invalid_attendance_request")


def test_tolerancias_ida_e_volta(client: TestClient) -> None:
    body = {"late_tolerance_minutes": 10, "early_leave_tolerance_minutes": 0}

    before = client.get("/timeclock-settings", headers=_AUTH).json()
    changed = client.put("/timeclock-settings", json=body, headers=_AUTH).json()

    assert before == {"late_tolerance_minutes": 5, "early_leave_tolerance_minutes": 5}
    assert changed == client.get("/timeclock-settings", headers=_AUTH).json() == body
    assert _attendance(client)["tolerances"] == body


@pytest.mark.parametrize(
    "body",
    [
        {"late_tolerance_minutes": 121, "early_leave_tolerance_minutes": 0},
        {"late_tolerance_minutes": 5, "early_leave_tolerance_minutes": -1},
        {"late_tolerance_minutes": 5},
        {"late_tolerance_minutes": True, "early_leave_tolerance_minutes": 5},
        {"late_tolerance_minutes": "5", "early_leave_tolerance_minutes": 5},
        {"late_tolerance_minutes": 5, "early_leave_tolerance_minutes": 5, "auto_sync": True},
    ],
)
def test_tolerancia_malformada_e_422_e_nao_grava(
    client: TestClient, world: World, body: dict[str, Any]
) -> None:
    response = client.put("/timeclock-settings", json=body, headers=_AUTH)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert world.config.find_tolerances(T1) is None


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("POST", "/units/%00/time-records/sync", {"source_id": CLOCK}),
        ("POST", _SYNC, {"source_id": " "}),
        ("GET", "/units/%20/attendance?first_day=2026-12-21&last_day=2026-12-21", None),
        ("GET", "/units/u1/attendance?first_day=2026-12-21&last_day=2026-12-21&employee_id=", None),
        ("GET", "/units/u%00/clock-people", None),
        ("POST", "/units/%20/employees/ana/clock-link", {"person_ref": REF_ANA}),
        ("POST", "/units/u1/employees/a%00/clock-link", {"person_ref": REF_ANA}),
        ("POST", _LINK, {"person_ref": "\x00"}),
        ("DELETE", "/units/%20/employees/ana/clock-link", None),
        ("DELETE", "/units/u1/employees/a%00/clock-link", None),
    ],
)
def test_identificador_invalido_e_422_sem_autorizar(
    client: TestClient, world: World, method: str, path: str, body: dict[str, str] | None
) -> None:
    response = client.request(method, path, json=body, headers=_AUTH)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert response.json()["code"] == "invalid_identifier"
    assert world.guard.calls == ["authenticate"]
