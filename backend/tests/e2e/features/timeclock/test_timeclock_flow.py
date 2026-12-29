"""O ponto pela API, com Postgres e RHiD falso: o aceite da issue #373 e a matriz de papéis."""

from http import HTTPStatus
from typing import Any

import pytest
from httpx import AsyncClient, Response

from tests.e2e.features.staff.conftest import (
    ADMIN_EMAIL,
    API,
    SENHA_PADRAO,
    auth,
    fazer_login,
)
from tests.e2e.features.timeclock.conftest import CPF_CARLA, DAY, SOURCE, Ponto
from tests.fakes.features.timeclock import afd_builder as afd
from tests.fakes.features.timeclock.rhid_server import EMAIL, PASSWORD, TOKEN, ScriptedAnswer

pytestmark = pytest.mark.e2e

_FORBIDDEN_BODY = {"detail": "acesso negado", "type": "forbidden"}
_PERIOD = f"first_day={DAY}&last_day={DAY}"


async def _call(
    ponto: Ponto,
    method: str,
    path: str,
    body: Any = None,  # noqa: ANN401
    *,
    tokens: dict[str, Any] | None = None,
) -> Response:
    return await ponto.client.request(
        method,
        f"{API}/units/{ponto.unit}/{path}",
        json=body,
        headers=auth(tokens or ponto.base.manager),
    )


async def _sync(ponto: Ponto) -> Response:
    return await _call(ponto, "POST", "time-records/sync", {"source_id": SOURCE})


async def _rows(ponto: Ponto) -> dict[str, dict[str, Any]]:
    response = await _call(ponto, "GET", f"attendance?{_PERIOD}")
    assert response.status_code == HTTPStatus.OK, response.text
    return {row["display_name"]: row for row in response.json()["rows"]}


async def _account(client: AsyncClient, ponto: Ponto, role: str, unit: str) -> dict[str, Any]:
    email = f"{role}-{unit[:8]}@cantina.com"
    response = await client.post(
        f"{API}/users",
        json={"email": email, "password": SENHA_PADRAO, "role": role, "unit_ids": [unit]},
        headers=auth(ponto.base.owner),
    )
    assert response.status_code == HTTPStatus.CREATED, response.text
    return await fazer_login(client, email)


async def test_do_relogio_ao_relatorio_sem_cpf_em_resposta_nenhuma(ponto: Ponto) -> None:
    owner = ponto.base.owner
    synced = await _sync(ponto)
    before = await _rows(ponto)
    people = await _call(ponto, "GET", "clock-people")
    everyone = await _call(ponto, "GET", "clock-people?include_never_punched=true", tokens=owner)
    refs = {person["name"]: person["person_ref"] for person in everyone.json()["people"]}
    linked = [
        await _call(
            ponto,
            "POST",
            f"employees/{ponto.ana}/clock-link",
            {"person_ref": refs["Ana no Relógio"]},
        ),
        await _call(
            ponto,
            "POST",
            f"employees/{ponto.carla}/clock-link",
            {"person_ref": refs["Carla"], "before_first_punch": True},
            tokens=owner,
        ),
    ]
    report = await _call(ponto, "GET", f"attendance?{_PERIOD}")
    after = {row["display_name"]: row for row in report.json()["rows"]}

    assert (synced.json()["imported_records"], synced.json()["has_more"]) == (3, False)
    # Sem vínculo ninguém faltou; com ele, a Carla, que nunca marcou, faltou de verdade.
    assert {n: (r["status"], r["linked"]) for n, r in before.items()} == {
        "Ana": ("pending", False),
        "Carla": ("pending", False),
    }
    # A matrícula da Ana era o CPF: ela segue reconhecível pelo nome.
    assert [(p["name"], p["registration"]) for p in people.json()["people"]] == [
        ("Ana no Relógio", None),
        ("Bruno", "0002"),
    ]
    assert [r.status_code for r in linked] == [HTTPStatus.NO_CONTENT] * 2, linked[1].text
    assert {n: (r["status"], r["worked_minutes"]) for n, r in after.items()} == {
        "Ana": ("on_time", 424),
        "Carla": ("absent", 0),
    }
    assert after["Ana"]["actual_in"] == f"{DAY}T15:58:00"
    assert report.json()["unidentified"] == {"people": 1, "punches": 1}

    shown = "".join(r.text for r in (synced, people, everyone, *linked, report))
    documents = [n for cpf in (afd.CPF_ANA, afd.CPF_BRUNO, CPF_CARLA) for n in (cpf, str(int(cpf)))]
    assert [s for s in (*documents, EMAIL, PASSWORD, TOKEN) if s in shown] == []


async def test_cobertura_desconhecida_sai_nula_e_ninguem_falta(ponto: Ponto) -> None:
    """O RHiD não disse quando o relógio se comunicou pela última vez."""
    ponto.rhid.devices.clear()
    synced = await _sync(ponto)
    people = await _call(
        ponto, "GET", "clock-people?include_never_punched=true", tokens=ponto.base.owner
    )
    carla = next(p for p in people.json()["people"] if p["name"] == "Carla")
    await _call(
        ponto,
        "POST",
        f"employees/{ponto.carla}/clock-link",
        {"person_ref": carla["person_ref"], "before_first_punch": True},
        tokens=ponto.base.owner,
    )

    report = (await _call(ponto, "GET", f"attendance?{_PERIOD}")).json()
    row = next(r for r in report["rows"] if r["display_name"] == "Carla")

    assert synced.json()["covered_until"] is None
    assert report["covered_until"] is None
    assert (row["status"], row["linked"], row["worked_minutes"]) == ("pending", True, None)


async def test_as_falhas_do_relogio_tem_codigo_proprio(ponto: Ponto) -> None:
    ponto.rhid.scripted["/login"] = [ScriptedAnswer(500) for _ in range(2)]
    down = await _sync(ponto)
    ponto.rhid.scripted["/login"] = [ScriptedAnswer(400, b"{}")]
    refused = await _call(ponto, "GET", "clock-people")
    ponto.rhid.scripted["/person"] = [ScriptedAnswer(200, b"[]")]
    strange = await _call(ponto, "GET", "clock-people")
    unknown = await _call(ponto, "POST", "time-records/sync", {"source_id": "outro"})
    long = await _call(ponto, "GET", "attendance?first_day=2026-11-01&last_day=2026-12-13")

    assert [(r.status_code, r.json()["code"]) for r in (down, refused, strange, unknown, long)] == [
        (503, "time_record_source_unavailable"),
        (502, "time_record_source_credentials_refused"),
        (502, "time_record_source_unexpected_answer"),
        (404, "time_record_source_not_configured"),
        (422, "invalid_attendance_request"),
    ]


async def test_matriz_papel_por_rota(ponto: Ponto) -> None:
    """Dono, gerente e RH na unidade deles; o restaurante inteiro só com o dono (ADR 7.4.0002)."""
    client, unit = ponto.client, ponto.unit
    admin = await fazer_login(client, ADMIN_EMAIL)
    as_owner = await client.post(
        f"{API}/auth/impersonation",
        json={"restaurant_id": ponto.base.restaurante_id},
        headers=auth(admin),
    )
    assert as_owner.status_code == HTTPStatus.OK, as_owner.text
    # ator → (alcança a unidade, alcança o restaurante inteiro)
    actors: dict[str, tuple[dict[str, Any], bool, bool]] = {
        "dono": (ponto.base.owner, True, True),
        "gerente da unidade": (await _account(client, ponto, "manager", unit), True, False),
        "gerente de outra": (
            await _account(client, ponto, "manager", ponto.base.unidade_b),
            False,
            False,
        ),
        "rh": (await _account(client, ponto, "hr", unit), True, False),
        "funcionario": (await _account(client, ponto, "employee", unit), False, False),
        "admin": (admin, False, False),
        "admin como dono": (as_owner.json(), True, True),
    }
    await _sync(ponto)
    people = await _call(
        ponto, "GET", "clock-people?include_never_punched=true", tokens=ponto.base.owner
    )
    refs = {person["name"]: person["person_ref"] for person in people.json()["people"]}
    bruno, carla = f"employees/{ponto.bruno}/clock-link", f"employees/{ponto.carla}/clock-link"
    settings = {"late_tolerance_minutes": 5, "early_leave_tolerance_minutes": 5}
    in_unit, whole = f"{API}/units/{unit}/", f"{API}/"

    for actor, (tokens, unit_reach, whole_reach) in actors.items():
        # Quem não pode desligar recebe 403 antes de se procurar o vínculo.
        routes: list[tuple[str, str, Any, HTTPStatus, bool]] = [
            (
                "POST",
                f"{in_unit}time-records/sync",
                {"source_id": SOURCE},
                HTTPStatus.OK,
                unit_reach,
            ),
            ("GET", f"{in_unit}attendance?{_PERIOD}", None, HTTPStatus.OK, unit_reach),
            ("GET", f"{in_unit}clock-people", None, HTTPStatus.OK, unit_reach),
            (
                "POST",
                f"{in_unit}{bruno}",
                {"person_ref": refs["Bruno"]},
                HTTPStatus.NO_CONTENT,
                unit_reach,
            ),
            ("DELETE", f"{in_unit}{bruno}", None, HTTPStatus.NO_CONTENT, unit_reach),
            (
                "GET",
                f"{in_unit}clock-people?include_never_punched=true",
                None,
                HTTPStatus.OK,
                whole_reach,
            ),
            (
                "POST",
                f"{in_unit}{carla}",
                {"person_ref": refs["Carla"], "before_first_punch": True},
                HTTPStatus.NO_CONTENT,
                whole_reach,
            ),
            ("GET", f"{whole}timeclock-settings", None, HTTPStatus.OK, whole_reach),
            ("PUT", f"{whole}timeclock-settings", settings, HTTPStatus.OK, whole_reach),
        ]
        for method, path, body, success, allowed in routes:
            response = await client.request(method, path, json=body, headers=auth(tokens))
            case = f"{actor}: {method} {path} -> {response.status_code} {response.text}"
            assert response.status_code == (success if allowed else HTTPStatus.FORBIDDEN), case
            if not allowed:
                assert response.json() == _FORBIDDEN_BODY, case


async def test_unidade_inexistente_e_403_como_a_alheia(ponto: Ponto) -> None:
    response = await ponto.client.get(
        f"{API}/units/nao-existe/attendance?{_PERIOD}", headers=auth(ponto.base.owner)
    )

    assert (response.status_code, response.json()) == (HTTPStatus.FORBIDDEN, _FORBIDDEN_BODY)


async def test_quem_esta_ligado_ao_ponto_nao_se_apaga(ponto: Ponto) -> None:
    """Issue #194: o Bruno está fora de toda escala, e só o vínculo o segura."""
    await _sync(ponto)
    people = await _call(ponto, "GET", "clock-people")
    ref = next(p["person_ref"] for p in people.json()["people"] if p["name"] == "Bruno")
    bruno = f"employees/{ponto.bruno}"
    linked = await _call(ponto, "POST", f"{bruno}/clock-link", {"person_ref": ref})

    refused = await _call(ponto, "DELETE", bruno)
    unlinked = await _call(ponto, "DELETE", f"{bruno}/clock-link")
    removed = await _call(ponto, "DELETE", bruno)

    assert refused.status_code == HTTPStatus.CONFLICT, refused.text
    assert "citado na escala ou no ponto" in refused.json()["detail"]
    assert [r.status_code for r in (linked, unlinked, removed)] == [HTTPStatus.NO_CONTENT] * 3
