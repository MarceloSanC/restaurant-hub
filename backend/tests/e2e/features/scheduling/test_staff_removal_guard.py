"""Apagar em staff o que a escala cita, pela API real (issue #194, ADR 0.0.0043).

Os registros são criados sem login: com ele a recusa seria a do login, que vem antes.
"""

from http import HTTPStatus

import pytest
from httpx import AsyncClient

from tests.e2e.features.scheduling.conftest import (
    SEGUNDA,
    criar_escala,
    criar_funcao,
    criar_funcionario,
)
from tests.e2e.features.staff.conftest import API, Cenario, auth

pytestmark = pytest.mark.e2e

_FAIXA = "00000000-0000-4000-8000-0000000000f1"
_VAGA = "00000000-0000-4000-8000-0000000000d1"
_ALOCACAO = "00000000-0000-4000-8000-0000000000a1"


async def _publicar(
    client: AsyncClient,
    headers: dict[str, str],
    schedule_url: str,
    version: int,
    ops: list[dict[str, object]],
) -> int:
    response = await client.post(
        f"{schedule_url}/publications",
        json={"expected_version": version, "operations": ops},
        headers=headers,
    )
    assert response.status_code == HTTPStatus.OK, response.text
    return int(response.json()["summary"]["version"])


def _vaga(funcao: str) -> list[dict[str, object]]:
    return [
        {
            "op": "enable_band",
            "band_id": _FAIXA,
            "start": f"{SEGUNDA}T10:00:00",
            "end": f"{SEGUNDA}T16:00:00",
        },
        {
            "op": "declare_demand",
            "demand_id": _VAGA,
            "band_id": _FAIXA,
            "job_function_id": funcao,
            "quantity": 1,
        },
    ]


def _aloca(employee_id: str) -> dict[str, object]:
    return {
        "op": "assign_employee",
        "assignment_id": _ALOCACAO,
        "demand_id": _VAGA,
        "employee_id": employee_id,
    }


async def test_funcionario_alocado_nao_se_apaga_e_a_escala_segue_legivel(
    client: AsyncClient, cenario: Cenario
) -> None:
    """A história da issue: aloca, tenta apagar, recebe 409, e a escala abre. Desligar funciona."""
    gerente = auth(cenario.manager)
    unidade = f"{API}/units/{cenario.unidade_a}"
    funcao = await criar_funcao(client, gerente, [cenario.unidade_a], "Cozinheiro")
    ana = await criar_funcionario(client, gerente, cenario.unidade_a, "Ana", funcao)
    escala = f"{unidade}/schedules/{await criar_escala(client, gerente, cenario.unidade_a)}"
    versao = await _publicar(client, gerente, escala, 1, [*_vaga(funcao), _aloca(ana)])

    apagar = await client.delete(f"{unidade}/employees/{ana}", headers=gerente)
    lida = await client.get(escala, headers=gerente)

    assert (apagar.status_code, lida.status_code) == (HTTPStatus.CONFLICT, HTTPStatus.OK), lida.text
    assert apagar.json()["type"] == "staff_error"
    assert "citado na escala ou no ponto" in apagar.json()["detail"]
    assert ana in lida.text

    # A saída que a mensagem indica. O registro fica, e a escala publicada segue legível.
    desligar = await client.post(f"{unidade}/employees/{ana}/termination", headers=gerente)
    relida = await client.get(escala, headers=gerente)
    assert desligar.status_code == HTTPStatus.OK, desligar.text
    assert relida.status_code == HTTPStatus.OK, relida.text
    assert (await client.delete(f"{unidade}/employees/{ana}", headers=gerente)).status_code == (
        HTTPStatus.CONFLICT
    )

    # Quem entrou na escala por engano sai dela, e então o cadastro pode ser apagado.
    await _publicar(
        client, gerente, escala, versao, [{"op": "unassign_employee", "assignment_id": _ALOCACAO}]
    )
    livre = await client.delete(f"{unidade}/employees/{ana}", headers=gerente)
    assert livre.status_code == HTTPStatus.NO_CONTENT, livre.text


async def test_funcao_pedida_na_escala_nao_se_apaga_mas_pode_sair_da_unidade(
    client: AsyncClient, cenario: Cenario
) -> None:
    """Sem ninguém na função, só a escala a segura. Tirá-la da unidade não quebra a escala."""
    gerente = auth(cenario.manager)
    unidades = [cenario.unidade_a, cenario.unidade_b]
    funcao = await criar_funcao(client, gerente, unidades, "Garçom")
    escala = (
        f"{API}/units/{cenario.unidade_a}/schedules/"
        f"{await criar_escala(client, gerente, cenario.unidade_a)}"
    )
    await _publicar(client, gerente, escala, 1, _vaga(funcao))

    apagar = await client.delete(f"{API}/job-functions/{funcao}", headers=gerente)
    assert apagar.status_code == HTTPStatus.CONFLICT, apagar.text
    assert "pedida em alguma escala" in apagar.json()["detail"]
    assert cenario.unidade_a not in apagar.text

    restringir = await client.put(
        f"{API}/job-functions/{funcao}/units",
        json={"unit_ids": [cenario.unidade_b]},
        headers=gerente,
    )
    lida = await client.get(escala, headers=gerente)
    assert restringir.status_code == HTTPStatus.OK, restringir.text
    assert lida.status_code == HTTPStatus.OK, lida.text
    demanda = lida.json()["bands"][0]["demands"][0]
    assert demanda["job_function_name"] == "Garçom"
    assert demanda["function_enabled_in_unit"] is False
