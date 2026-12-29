"""As rotas de delivery sobre os use cases reais e os fakes, sem banco."""

from collections.abc import Callable, Iterator
from datetime import timedelta
from http import HTTPStatus
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from restaurant_hub.features.delivery.adapters.inbound.http import (
    pos_import_router as pos_import_module,
)
from restaurant_hub.features.delivery.adapters.inbound.http import router as router_module
from restaurant_hub.features.delivery.adapters.inbound.http.dependencies import get_access_guard
from restaurant_hub.features.delivery.adapters.inbound.http.error_handlers import (
    register_delivery_error_handlers,
)
from restaurant_hub.shared.infrastructure.http.credential_no_store import declares_credential
from tests.fakes.features.delivery.in_memory_access_guard import (
    FakeAuthenticationRejected,
    FakeAuthorizationRejected,
)
from tests.unit.features.delivery.application.support import World
from tests.unit.features.delivery.domain.support import T1, U1, courier, delivery

pytestmark = pytest.mark.unit

_ANA = {"Authorization": "Bearer ana"}
_CALLS = ["authorize(manage_deliveries,None,u1)", "authorize(manage_deliveries,t1,u1)"]
_ADDRESSED = "/units/u1/deliveries/d1"
_NEW_DELIVERY = {"customer_name": "Ana", "address": "Rua B, 2", "amount_due": "12.5"}
_NEW_COURIER = {"name": "Rui", "phone": "11 90000-0000"}
_RUN = "/units/u1/runs/r1"
# As duas do BC: a da importação do PDV mora em módulo próprio (Stage 12.5).
_ROUTERS = (router_module, pos_import_module)
_PLAN = {"courier_id": "c1", "stops": [{"delivery_id": "d1", "expected_version": 1}]}

# (método, caminho, corpo, status)
_NOTHING_OPEN = {"open_from_previous_days": [], "open_from_previous_days_total": 0}
_ROUTES: dict[str, tuple[str, str, Any, HTTPStatus]] = {
    "list_couriers": ("GET", "/units/u1/couriers", None, HTTPStatus.OK),
    "create_courier": ("POST", "/units/u1/couriers", _NEW_COURIER, HTTPStatus.CREATED),
    "update_courier": (
        "PUT",
        "/units/u1/couriers/c1",
        {**_NEW_COURIER, "active": False, "expected_version": 1},
        HTTPStatus.OK,
    ),
    "list_deliveries": ("GET", "/units/u1/deliveries", None, HTTPStatus.OK),
    "create_delivery": ("POST", "/units/u1/deliveries", _NEW_DELIVERY, HTTPStatus.CREATED),
    "update_delivery": (
        "PUT",
        _ADDRESSED,
        {**_NEW_DELIVERY, "expected_version": 1},
        HTTPStatus.OK,
    ),
    "dispatch_delivery": (
        "POST",
        f"{_ADDRESSED}/dispatch",
        {"courier_id": "c1", "expected_version": 1},
        HTTPStatus.OK,
    ),
    "complete_delivery": (
        "POST",
        f"{_ADDRESSED}/completion",
        {"expected_version": 2},
        HTTPStatus.OK,
    ),
    "fail_delivery": (
        "POST",
        f"{_ADDRESSED}/failure",
        {"reason": "cancelled", "expected_version": 1},
        HTTPStatus.OK,
    ),
    "list_runs": ("GET", "/units/u1/runs", None, HTTPStatus.OK),
    "create_run": ("POST", "/units/u1/runs", _PLAN, HTTPStatus.CREATED),
    "get_run": ("GET", _RUN, None, HTTPStatus.OK),
    "update_run": ("PUT", _RUN, {**_PLAN, "stops": [], "expected_version": 1}, HTTPStatus.OK),
    "depart_run": ("POST", f"{_RUN}/departure", {"expected_version": 1}, HTTPStatus.OK),
    "cancel_run": ("POST", f"{_RUN}/cancellation", {"expected_version": 1}, HTTPStatus.OK),
    "complete_stop": ("POST", f"{_RUN}/stops/d1/completion", None, HTTPStatus.OK),
    "fail_stop": ("POST", f"{_RUN}/stops/d1/failure", {"reason": "other"}, HTTPStatus.OK),
    "get_courier_link": ("GET", f"{_RUN}/courier-link", None, HTTPStatus.OK),
    "issue_courier_link": ("POST", f"{_RUN}/courier-link", None, HTTPStatus.CREATED),
    "revoke_courier_link": ("DELETE", f"{_RUN}/courier-link", None, HTTPStatus.NO_CONTENT),
    "import_pos_orders": ("POST", "/units/u1/deliveries/pos-import", {}, HTTPStatus.OK),
}
# As que agem sobre a saída `r1`, que o teste monta antes.
_ON_STOPS = {"complete_stop", "fail_stop"}
_ON_A_LINK = {"get_courier_link", "issue_courier_link", "revoke_courier_link"}
_ON_A_RUN = {"get_run", "update_run", "depart_run", "cancel_run"} | _ON_STOPS | _ON_A_LINK


@pytest.fixture
def world() -> World:
    return World()


def _provides(use_case: object) -> Callable[[], object]:
    return lambda: use_case


@pytest.fixture
def client(world: World) -> Iterator[TestClient]:
    app = FastAPI()
    for module in _ROUTERS:
        app.include_router(module.router)
    register_delivery_error_handlers(app)
    app.dependency_overrides[get_access_guard] = lambda: world.guard
    for name, use_case in world.use_cases().items():
        # Os do entregador, sem login, são de `courier_router.py`.
        for module in (m for m in _ROUTERS if hasattr(m, f"_get_{name}")):
            provider = getattr(module, f"_get_{name}")
            app.dependency_overrides[provider] = _provides(use_case)
    with TestClient(app) as test_client:
        yield test_client


def _call(client: TestClient, name: str, **changes: object) -> Any:  # noqa: ANN401 — o JSON
    method, path, body, status = _ROUTES[name]
    json = {**body, **changes} if body is not None else None
    response = client.request(method, path, json=json, headers=_ANA)
    assert response.status_code == status, response.text
    return response.json() if response.content else None


def test_a_tabela_cobre_o_router_inteiro() -> None:
    routes = {r.name for m in _ROUTERS for r in m.router.routes if isinstance(r, APIRoute)}

    assert routes == set(_ROUTES)


def test_nenhuma_rota_leva_dado_de_cliente_no_endereco() -> None:
    """Path e query vão para o log de acesso (ADR 12.1.0002)."""
    addressed = {
        param.name
        for module in _ROUTERS
        for route in module.router.routes
        if isinstance(route, APIRoute)
        for param in (*route.dependant.path_params, *route.dependant.query_params)
    }

    assert addressed == {
        "unit_id",
        "courier_id",
        "delivery_id",
        "run_id",
        "day",
        "include_inactive",
    }


@pytest.mark.parametrize("name", sorted(_ROUTES))
def test_a_rota_autoriza_a_unidade_do_path_e_o_use_case_de_novo(
    client: TestClient, world: World, name: str
) -> None:
    if name == "complete_delivery":
        _call(client, "dispatch_delivery")
        world.guard.calls.clear()
    if name in _ON_A_RUN:
        world.plan_run(departed=name in _ON_STOPS)

    _call(client, name)

    assert world.guard.calls == ["authenticate", *_CALLS]


@pytest.mark.parametrize("name", sorted(_ROUTES))
def test_sem_credencial_ou_sem_permissao_a_recusa_sobe_e_nada_e_gravado(
    client: TestClient, world: World, name: str
) -> None:
    method, path, body, _ = _ROUTES[name]
    world.guard.grants.clear()
    if name in _ON_A_RUN:
        world.plan_run(departed=name in _ON_STOPS)
    couriers, deliveries = dict(world.couriers._couriers), dict(world.deliveries._deliveries)
    runs, links = dict(world.runs._runs), dict(world.links.links)

    with pytest.raises(FakeAuthenticationRejected):
        client.request(method, path, json=body)
    with pytest.raises(FakeAuthorizationRejected):
        client.request(method, path, json=body, headers=_ANA)

    assert world.guard.calls == ["authenticate", "authenticate", _CALLS[0]]
    assert world.couriers._couriers == couriers
    assert {i: d.version for i, d in world.deliveries._deliveries.items()} == {
        i: d.version for i, d in deliveries.items()
    }
    assert {i: r.version for i, r in world.runs._runs.items()} == {
        i: r.version for i, r in runs.items()
    }
    assert world.links.links == links


def test_o_entregador_pela_borda(client: TestClient, world: World) -> None:
    world.couriers.add(courier("c2", name="Bia", active=False))

    created = _call(client, "create_courier")
    updated = _call(client, "update_courier")
    active = client.get("/units/u1/couriers", headers=_ANA).json()
    everyone = client.get("/units/u1/couriers?include_inactive=true", headers=_ANA).json()

    assert created == {**_NEW_COURIER, "courier_id": created["courier_id"], "active": True} | {
        "version": 1
    }
    assert updated == {**_NEW_COURIER, "courier_id": "c1", "active": False, "version": 2}
    assert active == [created]
    assert [c["name"] for c in everyone] == ["Bia", "Rui", "Rui"]
    assert updated in everyone


def test_a_entrega_pela_borda(client: TestClient) -> None:
    created = _call(client, "create_delivery", customer_phone="11 95555-4444", note="Sem cebola")
    edited = _call(client, "update_delivery")
    dispatched = _call(client, "dispatch_delivery", expected_version=2)
    delivered = _call(client, "complete_delivery", expected_version=3)
    listed = _call(client, "list_deliveries")

    assert created == {
        "delivery_id": created["delivery_id"],
        "status": "pending",
        "customer": {"name": "Ana", "address": "Rua B, 2", "phone": "11 95555-4444"},
        "amount_due": "12.50",
        "note": "Sem cebola",
        "courier_id": None,
        "not_delivered_reason": None,
        "created_at": "2026-12-28T22:00:00Z",
        "dispatched_at": None,
        "finished_at": None,
        "version": 1,
    }
    assert edited["customer"] == {"name": "Ana", "address": "Rua B, 2", "phone": None}
    assert (edited["note"], edited["version"]) == (None, 2)
    assert (dispatched["status"], dispatched["courier_id"]) == ("en_route", "c1")
    assert dispatched["dispatched_at"] == "2026-12-28T22:00:00Z"
    assert (delivered["status"], delivered["finished_at"]) == ("delivered", "2026-12-28T22:00:00Z")
    assert listed == {"day": "2026-12-28", "deliveries": [delivered, created], **_NOTHING_OPEN}


@pytest.mark.parametrize(
    ("nome", "outro", "codigo"),
    [
        ("create_courier", {"name": "Bia"}, "courier_request_reused"),
        ("create_delivery", {"amount_due": "13"}, "delivery_request_reused"),
    ],
)
def test_o_envio_repetido_responde_o_que_ja_foi_criado(
    client: TestClient, nome: str, outro: dict[str, str], codigo: str
) -> None:
    chave = "6f1c1f0e-6a55-4d5c-9a53-0d8f6f1f2a11"
    _, caminho, corpo, _ = _ROUTES[nome]

    primeiro = _call(client, nome, request_id=chave)

    assert _call(client, nome, request_id=chave.upper()) == primeiro
    assert "request_id" not in primeiro
    reusada = client.post(caminho, json={**corpo, **outro, "request_id": chave}, headers=_ANA)
    assert (reusada.status_code, reusada.json()["code"]) == (409, codigo)
    malformada = client.post(caminho, json={**corpo, "request_id": "1"}, headers=_ANA)
    assert malformada.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


@pytest.mark.parametrize("nome", ["update_courier", "update_delivery"])
def test_a_correcao_nao_aceita_chave_de_envio(client: TestClient, nome: str) -> None:
    metodo, caminho, corpo, _ = _ROUTES[nome]

    resposta = client.request(
        metodo,
        caminho,
        json={**corpo, "request_id": "6f1c1f0e-6a55-4d5c-9a53-0d8f6f1f2a11"},
        headers=_ANA,
    )

    assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


def test_a_entrega_que_nao_aconteceu_leva_o_motivo(client: TestClient) -> None:
    failed = _call(client, "fail_delivery")

    assert (failed["status"], failed["not_delivered_reason"]) == ("not_delivered", "cancelled")


def test_o_dado_vencido_sai_nulo_e_a_entrega_continua(client: TestClient, world: World) -> None:
    world.deliveries.erase_customer_data(world.clock.now())

    (erased,) = _call(client, "list_deliveries")["deliveries"]

    assert (erased["customer"], erased["note"]) == (None, None)
    assert erased["amount_due"] == "45.90"


def test_o_dia_pedido_vai_ao_use_case(client: TestClient) -> None:
    response = client.get("/units/u1/deliveries?day=2026-12-27", headers=_ANA)

    assert response.json() == {"day": "2026-12-27", "deliveries": [], **_NOTHING_OPEN}


def test_o_que_ficou_aberto_ontem_sai_a_parte_na_lista_de_hoje(
    client: TestClient, world: World
) -> None:
    run = _call(client, "create_run")
    (delivery_,) = (stop["delivery"] for stop in run["stops"])
    world.clock.advance(timedelta(days=1))

    for name, field, still_open in (
        ("list_deliveries", "deliveries", delivery_),
        ("list_runs", "runs", run),
    ):
        assert _call(client, name) == {
            "day": "2026-12-29",
            field: [],
            "open_from_previous_days": [still_open],
            "open_from_previous_days_total": 1,
        }


@pytest.mark.parametrize("day", ["9999-12-31", "hoje", "2026-02-30"])
def test_dia_impossivel_e_422_e_nunca_500(client: TestClient, day: str) -> None:
    response = client.get("/units/u1/deliveries", params={"day": day}, headers=_ANA)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


def test_unidade_sem_fuso_e_409(client: TestClient, world: World) -> None:
    world.timezones.zones.pop((T1, U1))

    response = client.get("/units/u1/deliveries", headers=_ANA)

    assert (response.status_code, response.json()["code"]) == (409, "unit_timezone_unavailable")


@pytest.mark.parametrize("name", sorted(_ROUTES))
@pytest.mark.parametrize("segment", ["u1", "c1", "d1", "r1"])
def test_identificador_invalido_no_path_e_422_sem_autorizar(
    client: TestClient, world: World, name: str, segment: str
) -> None:
    method, path, body, _ = _ROUTES[name]
    if f"/{segment}" not in path:
        return

    for broken in ("%00", "%20"):
        response = client.request(
            method, path.replace(f"/{segment}", f"/{broken}"), json=body, headers=_ANA
        )
        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        assert response.json()["code"] == "invalid_identifier"
    assert world.guard.calls == ["authenticate"] * 2


def test_a_saida_pela_borda(client: TestClient, world: World) -> None:
    world.deliveries.add(delivery("d2"))
    created = _call(
        client,
        "create_run",
        stops=[{"delivery_id": i, "expected_version": 1} for i in ("d2", "d1")],
    )
    path = f"/units/u1/runs/{created['run_id']}"
    left = client.post(f"{path}/departure", json={"expected_version": 1}, headers=_ANA).json()
    client.post(f"{path}/stops/d1/completion", headers=_ANA)
    ended = client.post(
        f"{path}/stops/d2/failure", json={"reason": "customer_absent"}, headers=_ANA
    ).json()
    listed = _call(client, "list_runs")

    assert {k: v for k, v in created.items() if k not in ("run_id", "stops")} == {
        "status": "planned",
        "courier_id": "c1",
        "created_at": "2026-12-28T22:00:00Z",
        "departed_at": None,
        "finished_at": None,
        "version": 1,
    }
    first = created["stops"][0]
    assert first["delivery"]["delivery_id"] == "d2"
    assert first["map_url"].startswith("https://www.google.com/maps/dir/?api=1&destination=Rua")
    assert {k: v for k, v in first.items() if k not in ("delivery", "map_url")} == {
        "settled_by": None,
        "outcome": None,
        "not_delivered_reason": None,
        "finished_at": None,
    }
    assert (left["status"], left["departed_at"]) == ("en_route", "2026-12-28T22:00:00Z")
    assert (ended["status"], ended["finished_at"]) == ("finished", "2026-12-28T22:00:00Z")
    assert [(s["outcome"], s["not_delivered_reason"], s["settled_by"]) for s in ended["stops"]] == [
        ("not_delivered", "customer_absent", "team"),
        ("delivered", None, "team"),
    ]
    assert listed == {"day": "2026-12-28", "runs": [ended], **_NOTHING_OPEN}


@pytest.mark.parametrize(
    "changes",
    [
        {"courier_id": "c\x00"},
        {"stops": [{"delivery_id": i, "expected_version": 1} for i in ("d1", " ")]},
        {"stops": [{"delivery_id": "\x00", "expected_version": 1}]},
    ],
)
def test_identificador_invalido_no_corpo_da_saida_e_422_sem_autorizar(
    client: TestClient, world: World, changes: dict[str, Any]
) -> None:
    for name in ("create_run", "update_run"):
        method, path, body, _ = _ROUTES[name]
        response = client.request(method, path, json={**body, **changes}, headers=_ANA)
        assert (response.status_code, response.json()["code"]) == (422, "invalid_identifier")
    assert world.guard.calls == ["authenticate"] * 2


def test_entregador_invalido_no_corpo_e_422_sem_autorizar(client: TestClient, world: World) -> None:
    response = client.post(
        f"{_ADDRESSED}/dispatch",
        json={"courier_id": "c\x00", "expected_version": 1},
        headers=_ANA,
    )

    assert (response.status_code, response.json()["code"]) == (422, "invalid_identifier")
    assert world.guard.calls == ["authenticate"]


def test_o_link_do_entregador_pela_borda_da_equipe(client: TestClient, world: World) -> None:
    world.plan_run()

    before = _call(client, "get_courier_link")
    issued = _call(client, "issue_courier_link")
    during = _call(client, "get_courier_link")
    swapped = _call(client, "issue_courier_link")
    for _ in range(2):
        assert _call(client, "revoke_courier_link") is None
    after = _call(client, "get_courier_link")

    assert before == after == {"issued_at": None}
    assert issued == {"courier_token": "token-1", "issued_at": "2026-12-28T22:00:00Z"}
    assert during == {"issued_at": "2026-12-28T22:00:00Z"}
    assert swapped["courier_token"] == "token-2"

    _call(client, "cancel_run")
    refused = client.post(f"{_RUN}/courier-link", headers=_ANA)
    assert (refused.status_code, refused.json()["code"]) == (409, "run_already_closed")


def test_a_resposta_com_o_link_declara_que_e_credencial() -> None:
    declared = {
        route.name
        for route in router_module.router.routes
        if isinstance(route, APIRoute) and declares_credential(route.response_model)
    }

    assert declared == {"issue_courier_link"}
