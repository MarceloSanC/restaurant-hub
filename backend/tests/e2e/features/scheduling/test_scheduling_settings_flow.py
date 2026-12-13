"""E2E da configuração de escala do restaurante — o critério de aceite da Stage 4.8 (issue #285).

Contra Postgres real, pela API: o dono grava a configuração e ela vale dali para frente — a
escala criada depois nasce no calendário gravado, a já gravada guarda o seu, a avaliação
seguinte usa a validação gravada, e a violação que só existe porque a validação mudou aparece
sem recusar nem pedir aceite numa publicação que não a introduziu (ADR 4.8.0001 §5); a
transição de calendário fica declarada (§6). Mais o 409 otimista e o isolamento entre
restaurantes.
"""

from http import HTTPStatus
from typing import Any

import pytest
from httpx import AsyncClient, Response

from tests.e2e.features.scheduling.conftest import (
    API,
    SEGUNDA,
    Escala,
    auth,
    criar_escala,
)
from tests.e2e.features.scheduling.test_scheduling_authorization import (
    _dono_de_outro_restaurante,
)
from tests.fakes.shared.recording_email_sender import RecordingEmailSender

pytestmark = pytest.mark.e2e

_URL = f"{API}/scheduling-settings"
_TERCA = "2030-01-08"
_SEGUNDA_SEGUINTE = "2030-01-14"
_QUARTA_SEGUINTE = "2030-01-16"


def _ids(n: int) -> str:
    return f"{n:08d}-0000-4000-8000-000000000000"


def _faixa(n: int, dia: str, ate: int, escala: Escala, quem: str | None) -> list[dict[str, Any]]:
    """Faixa `dia` 10h-`ate`h com demanda de cozinheiro N=1 e, se houver, a alocação de `quem`."""
    ops: list[dict[str, Any]] = [
        {
            "op": "enable_band",
            "band_id": _ids(n),
            "start": f"{dia}T10:00:00",
            "end": f"{dia}T{ate}:00:00",
        },
        {
            "op": "declare_demand",
            "demand_id": _ids(n + 1),
            "band_id": _ids(n),
            "job_function_id": escala.funcao,
            "quantity": 1,
        },
    ]
    if quem is not None:
        ops.append(
            {
                "op": "assign_employee",
                "assignment_id": _ids(n + 2),
                "demand_id": _ids(n + 1),
                "employee_id": quem,
            }
        )
    return ops


async def _publicar(
    client: AsyncClient, escala: Escala, sid: str, versao: int, ops: list[dict[str, Any]]
) -> Response:
    return await client.post(
        f"{API}/units/{escala.unidade}/schedules/{sid}/publications",
        json={"expected_version": versao, "operations": ops},
        headers=auth(escala.base.manager),
    )


async def _gravar_teto_curto_e_quarta(client: AsyncClient, escala: Escala) -> dict[str, Any]:
    """O dono lê os defaults e grava: semana na quarta, teto diário de 5h em `block`."""
    dono = auth(escala.base.owner)
    lida = await client.get(_URL, headers=dono)
    assert lida.status_code == HTTPStatus.OK, lida.text
    corpo = lida.json()
    assert corpo["version"] == 0
    corpo.pop("version")
    corpo["calendar"]["week_start"] = "wednesday"
    corpo["validation"]["daily_cap"] = {"enabled": True, "mode": "block"}
    corpo["validation"]["daily_cap_minutes"] = 300
    gravada = await client.put(_URL, json={**corpo, "expected_version": 0}, headers=dono)
    assert gravada.status_code == HTTPStatus.OK, gravada.text
    assert gravada.json() == {**corpo, "version": 1}
    return corpo


async def test_a_configuracao_gravada_vale_dali_para_frente(
    client: AsyncClient, escala: Escala
) -> None:
    gerente = auth(escala.base.manager)
    # Antes: escala da segunda (calendário default) com Ana 6h na segunda — nenhuma violação.
    sid = await criar_escala(client, gerente, escala.unidade)
    antes = await _publicar(client, escala, sid, 1, _faixa(10, SEGUNDA, 16, escala, escala.ana_id))
    assert antes.status_code == HTTPStatus.OK, antes.text
    assert antes.json()["violations"] == []

    await _gravar_teto_curto_e_quarta(client, escala)

    # A avaliação seguinte usa a validação gravada: a escala já gravada passa a mostrar o teto.
    lida = await client.get(f"{API}/units/{escala.unidade}/schedules/{sid}", headers=gerente)
    assert lida.status_code == HTTPStatus.OK, lida.text
    assert lida.json()["summary"]["first_day"] == SEGUNDA  # guarda o calendário em que nasceu
    assert [(v["policy"], v["mode"]) for v in lida.json()["violations"]] == [("daily_cap", "block")]

    # A violação pré-existente não recusa nem pede aceite numa publicação que não a introduziu.
    alheia = await _publicar(client, escala, sid, 4, _faixa(20, _TERCA, 12, escala, None))
    assert alheia.status_code == HTTPStatus.OK, alheia.text
    assert alheia.json()["summary"]["version"] == 6  # noqa: PLR2004
    assert [v["policy"] for v in alheia.json()["violations"]] == ["daily_cap"]

    # A mesma regra recusa a que o lote introduz: Bruno 6h na terça, com o teto de 5h.
    introduz = await _publicar(
        client, escala, sid, 6, _faixa(30, _TERCA, 16, escala, escala.bruno_id)
    )
    assert introduz.status_code == HTTPStatus.UNPROCESSABLE_ENTITY, introduz.text
    assert introduz.json()["code"] == "blocking_violations"
    assert [v["employee_id"] for v in introduz.json()["violations"]] == [escala.bruno_id]

    # A escala criada depois nasce no calendário gravado (quarta); a segunda desalinhou.
    desalinhada = await client.post(
        f"{API}/units/{escala.unidade}/schedules",
        json={"first_day": _SEGUNDA_SEGUINTE},
        headers=gerente,
    )
    assert desalinhada.status_code == HTTPStatus.UNPROCESSABLE_ENTITY, desalinhada.text
    assert desalinhada.json()["code"] == "invalid_schedule_period"
    nova = await criar_escala(client, gerente, escala.unidade, _QUARTA_SEGUINTE)
    resumo = await client.get(f"{API}/units/{escala.unidade}/schedules/{nova}", headers=gerente)
    assert (resumo.json()["summary"]["first_day"], resumo.json()["summary"]["last_day"]) == (
        _QUARTA_SEGUINTE,
        "2030-01-22",
    )


async def test_gravacao_sobre_versao_vencida_e_409_e_nada_muda(
    client: AsyncClient, escala: Escala
) -> None:
    corpo = await _gravar_teto_curto_e_quarta(client, escala)
    dono = auth(escala.base.owner)
    outra = {**corpo, "calendar": {"week_start": "friday", "day_cutoff": "04:00"}}
    recusa = await client.put(_URL, json={**outra, "expected_version": 0}, headers=dono)
    assert recusa.status_code == HTTPStatus.CONFLICT, recusa.text
    assert (recusa.json()["expected_version"], recusa.json()["current_version"]) == (0, 1)
    lida = await client.get(_URL, headers=dono)
    assert lida.json() == {**corpo, "version": 1}

    segunda = await client.put(_URL, json={**outra, "expected_version": 1}, headers=dono)
    assert segunda.status_code == HTTPStatus.OK, segunda.text
    assert segunda.json()["version"] == 2  # noqa: PLR2004
    assert segunda.json()["calendar"] == {"week_start": "friday", "day_cutoff": "04:00"}


async def test_o_dono_de_outro_restaurante_grava_so_a_propria(
    client: AsyncClient, escala: Escala, caixa_de_entrada: RecordingEmailSender
) -> None:
    corpo = await _gravar_teto_curto_e_quarta(client, escala)
    outro = auth(await _dono_de_outro_restaurante(client, caixa_de_entrada))

    dele = await client.get(_URL, headers=outro)
    assert dele.status_code == HTTPStatus.OK, dele.text
    assert dele.json()["version"] == 0
    assert dele.json()["calendar"] == {"week_start": "monday", "day_cutoff": "05:00"}

    sexta = {**corpo, "calendar": {"week_start": "friday", "day_cutoff": "05:00"}}
    gravada = await client.put(_URL, json={**sexta, "expected_version": 0}, headers=outro)
    assert gravada.status_code == HTTPStatus.OK, gravada.text

    deste = await client.get(_URL, headers=auth(escala.base.owner))
    assert deste.json() == {**corpo, "version": 1}
