"""Os painéis do hub pela API, com Postgres e RHiD falso: o aceite da issue #399.

A unidade A tem escala (duas vagas em `DAY`) e relógio; a B não tem nenhum dos dois.
"""

from http import HTTPStatus
from typing import Any

import pytest
from httpx import AsyncClient, Response

from tests.e2e.features.identity.conftest import login_do_dono
from tests.e2e.features.staff.conftest import (
    ADMIN_EMAIL,
    API,
    SENHA_PADRAO,
    auth,
    fazer_login,
)
from tests.e2e.features.timeclock.conftest import DAY, SOURCE, Ponto
from tests.fakes.shared.recording_email_sender import RecordingEmailSender

pytestmark = pytest.mark.e2e

_FORBIDDEN_BODY = {"detail": "acesso negado", "type": "forbidden"}


async def _overview(ponto: Ponto, tokens: dict[str, Any], unit_id: str = "general") -> Response:
    return await ponto.client.get(
        f"{API}/hub/overview",
        params={"unit_id": unit_id, "first_day": DAY, "last_day": DAY},
        headers=auth(tokens),
    )


async def _account(ponto: Ponto, role: str, *units: str) -> dict[str, Any]:
    email = f"{role}-{len(units)}@cantina.com"
    response = await ponto.client.post(
        f"{API}/users",
        json={"email": email, "password": SENHA_PADRAO, "role": role, "unit_ids": units},
        headers=auth(ponto.base.owner),
    )
    assert response.status_code == HTTPStatus.CREATED, response.text
    return await fazer_login(ponto.client, email)


async def _sync_and_link(ponto: Ponto) -> None:
    owner = auth(ponto.base.owner)
    unit = f"{API}/units/{ponto.unit}"
    synced = await ponto.client.post(
        f"{unit}/time-records/sync", json={"source_id": SOURCE}, headers=owner
    )
    assert synced.status_code == HTTPStatus.OK, synced.text
    people = await ponto.client.get(
        f"{unit}/clock-people?include_never_punched=true", headers=owner
    )
    refs = {person["name"]: person["person_ref"] for person in people.json()["people"]}
    for employee, name in ((ponto.ana, "Ana no Relógio"), (ponto.carla, "Carla")):
        linked = await ponto.client.post(
            f"{unit}/employees/{employee}/clock-link",
            json={"person_ref": refs[name], "before_first_punch": True},
            headers=owner,
        )
        assert linked.status_code == HTTPStatus.NO_CONTENT, linked.text


async def test_a_unidade_geral_mostra_o_que_se_sabe_e_o_que_nao_se_sabe(ponto: Ponto) -> None:
    await _sync_and_link(ponto)

    response = await _overview(ponto, ponto.base.owner)

    assert response.status_code == HTTPStatus.OK, response.text
    body = response.json()
    units = {unit["unit_id"]: unit for unit in body["units"]}
    a, b = units[ponto.unit], units[ponto.base.unidade_b]
    assert [unit["name"] for unit in body["units"]] == ["Filial Centro", "Filial Praia"]
    assert (a["days_without_schedule"], a["has_clock"], a["covered_until"] is None) == (
        0,
        True,
        False,
    )
    assert (b["days_without_schedule"], b["has_clock"], b["covered_until"], b["last_sync_at"]) == (
        1,
        False,
        None,
        None,
    )
    coverage = {row["unit_id"]: row for row in body["coverage"]}
    assert (coverage[a["unit_id"]]["demanded_slots"], coverage[a["unit_id"]]["filled_slots"]) == (
        2,
        2,
    )
    assert coverage[b["unit_id"]]["demanded_slots"] is None
    hours = {row["display_name"]: row for row in body["hours"]}
    # O Bruno marcou uma vez sem vínculo: não se sabe quem é, e ele não aparece.
    assert {
        name: (row["scheduled_minutes"], row["worked_minutes"], row["compared_minutes"])
        for name, row in hours.items()
    } == {"Ana": (420, 424, 420), "Carla": (420, 0, 420)}
    assert {(row["status"], row["count"]) for row in body["attendance"]} == {
        ("on_time", 1),
        ("absent", 1),
    }


async def test_ponto_nao_sincronizado_nao_vira_falta_nem_zero(ponto: Ponto) -> None:
    body = (await _overview(ponto, ponto.base.manager, ponto.unit)).json()

    assert [unit["unit_id"] for unit in body["units"]] == [ponto.unit]
    assert (body["units"][0]["has_clock"], body["units"][0]["covered_until"]) == (True, None)
    assert [(row["status"], row["count"]) for row in body["attendance"]] == [("pending", 2)]
    assert {
        (row["worked_minutes"], row["compared_minutes"], row["unknown_shifts"])
        for row in body["hours"]
    } == {(None, 0, 1)}


async def test_quem_ve_o_que(ponto: Ponto) -> None:
    a, b = ponto.unit, ponto.base.unidade_b
    admin = await fazer_login(ponto.client, ADMIN_EMAIL)
    as_owner = await ponto.client.post(
        f"{API}/auth/impersonation",
        json={"restaurant_id": ponto.base.restaurante_id},
        headers=auth(admin),
    )
    # ator → as unidades de cada alcance pedido; None = 403.
    expected: dict[str, tuple[dict[str, Any], dict[str, list[str] | None]]] = {
        "dono": (ponto.base.owner, {"general": [a, b], a: [a], b: [b]}),
        "gerente das duas": (ponto.base.manager, {"general": [a, b], a: [a], b: [b]}),
        "gerente da B": (
            await _account(ponto, "manager", b),
            {"general": [b], a: None, b: [b]},
        ),
        "rh": (await _account(ponto, "hr", a, b), {"general": None, a: None}),
        "funcionario": (await _account(ponto, "employee", a), {"general": None, a: None}),
        "admin": (admin, {"general": None, a: None}),
        "admin como dono": (as_owner.json(), {"general": [a, b], a: [a]}),
    }

    for actor, (tokens, scopes) in expected.items():
        for scope, units in scopes.items():
            response = await _overview(ponto, tokens, scope)
            case = f"{actor}: {scope} -> {response.status_code} {response.text}"
            if units is None:
                assert response.status_code == HTTPStatus.FORBIDDEN, case
                assert response.json() == _FORBIDDEN_BODY, case
            else:
                assert response.status_code == HTTPStatus.OK, case
                assert [u["unit_id"] for u in response.json()["units"]] == units, case


async def test_outro_restaurante_nao_ve_nem_soma_estas_unidades(
    ponto: Ponto, client: AsyncClient, caixa_de_entrada: RecordingEmailSender
) -> None:
    admin = await fazer_login(client, ADMIN_EMAIL)
    created = await client.post(
        f"{API}/restaurants",
        json={"name": "Outro", "owner": {"email": "dono@outro.com"}},
        headers=auth(admin),
    )
    assert created.status_code == HTTPStatus.CREATED, created.text
    stranger = await login_do_dono(client, caixa_de_entrada, "dono@outro.com")

    general = await _overview(ponto, stranger)
    foreign = await _overview(ponto, stranger, ponto.unit)
    missing = await _overview(ponto, stranger, "nao-existe")

    assert (general.status_code, general.json()["units"]) == (HTTPStatus.OK, [])
    for response in (foreign, missing):
        assert (response.status_code, response.json()) == (HTTPStatus.FORBIDDEN, _FORBIDDEN_BODY)


async def test_a_troca_de_fuso_aparece_na_unidade(ponto: Ponto) -> None:
    owner = auth(ponto.base.owner)
    changed = await ponto.client.patch(
        f"{API}/restaurants/{ponto.base.restaurante_id}/units/{ponto.base.unidade_b}",
        json={"timezone": "America/Manaus"},
        headers=owner,
    )
    assert changed.status_code == HTTPStatus.OK, changed.text

    units = (await _overview(ponto, ponto.base.owner)).json()["units"]

    assert [unit["timezone"] for unit in units] == ["America/Sao_Paulo", "America/Manaus"]
