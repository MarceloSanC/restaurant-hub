"""E2E do aviso por e-mail ao publicar a escala — o critério da Stage 4.6 (issue #307).

Contra Postgres real, pela API, com o `EmailSender` de teste ligado no composition root de
produção: com `notify_on_publish` gravado pelo dono, publicar envia e-mail ao e-mail de login
de cada funcionário afetado; desligado, não envia. Ana (com login) é alocada; Bruno (com login)
não tem turno mudado e não recebe.
"""

from http import HTTPStatus
from typing import Any

import pytest
from httpx import AsyncClient, Response

from tests.e2e.features.scheduling.conftest import (
    SEGUNDA,
    Escala,
    criar_escala,
)
from tests.e2e.features.staff.conftest import API, auth
from tests.fakes.shared.recording_email_sender import RecordingEmailSender

pytestmark = pytest.mark.e2e

_URL = f"{API}/scheduling-settings"


def _ids(n: int) -> str:
    return f"{n:08d}-0000-4000-8000-000000000000"


def _faixa_da_ana(escala: Escala) -> list[dict[str, Any]]:
    """Segunda 10h-16h, uma vaga de cozinheiro, com Ana alocada."""
    return [
        {
            "op": "enable_band",
            "band_id": _ids(1),
            "start": f"{SEGUNDA}T10:00:00",
            "end": f"{SEGUNDA}T16:00:00",
        },
        {
            "op": "declare_demand",
            "demand_id": _ids(2),
            "band_id": _ids(1),
            "job_function_id": escala.funcao,
            "quantity": 1,
        },
        {
            "op": "assign_employee",
            "assignment_id": _ids(3),
            "demand_id": _ids(2),
            "employee_id": escala.ana_id,
        },
    ]


async def _gravar_aviso(client: AsyncClient, escala: Escala, *, ligado: bool) -> None:
    dono = auth(escala.base.owner)
    lida = await client.get(_URL, headers=dono)
    assert lida.status_code == HTTPStatus.OK, lida.text
    corpo = lida.json()
    assert corpo["notify_on_publish"] is False  # o default
    versao = corpo.pop("version")
    corpo["notify_on_publish"] = ligado
    gravada = await client.put(_URL, json={**corpo, "expected_version": versao}, headers=dono)
    assert gravada.status_code == HTTPStatus.OK, gravada.text
    assert gravada.json()["notify_on_publish"] is ligado


async def _publicar(
    client: AsyncClient, escala: Escala, sid: str, ops: list[dict[str, Any]]
) -> Response:
    return await client.post(
        f"{API}/units/{escala.unidade}/schedules/{sid}/publications",
        json={"expected_version": 1, "operations": ops},
        headers=auth(escala.base.manager),
    )


async def test_ligado_publicar_envia_ao_login_da_afetada(
    client: AsyncClient, escala: Escala, caixa_de_entrada: RecordingEmailSender
) -> None:
    await _gravar_aviso(client, escala, ligado=True)
    sid = await criar_escala(client, auth(escala.base.manager), escala.unidade)
    antes = len(caixa_de_entrada.sent)

    publicada = await _publicar(client, escala, sid, _faixa_da_ana(escala))

    assert publicada.status_code == HTTPStatus.OK, publicada.text
    (aviso,) = caixa_de_entrada.sent[antes:]
    assert aviso.to == "ana@cantina.com"
    assert aviso.subject == "Sua escala de 07/01/2030 a 13/01/2030 mudou"
    assert "- seg 07/01, 10:00–16:00 · Cozinheiro" in aviso.body_text
    # `app_base_url` default; a tela que o papel funcionário abre (ADR 4.7.0001).
    assert aviso.body_text.endswith("http://localhost:8000/minha-escala?semana=2030-01-07\n")


async def test_desligado_publicar_nao_envia(
    client: AsyncClient, escala: Escala, caixa_de_entrada: RecordingEmailSender
) -> None:
    await _gravar_aviso(client, escala, ligado=False)
    sid = await criar_escala(client, auth(escala.base.manager), escala.unidade)
    antes = len(caixa_de_entrada.sent)

    publicada = await _publicar(client, escala, sid, _faixa_da_ana(escala))

    assert publicada.status_code == HTTPStatus.OK, publicada.text
    assert caixa_de_entrada.sent[antes:] == ()


async def test_sem_configuracao_gravada_publicar_nao_envia(
    client: AsyncClient, escala: Escala, caixa_de_entrada: RecordingEmailSender
) -> None:
    sid = await criar_escala(client, auth(escala.base.manager), escala.unidade)
    antes = len(caixa_de_entrada.sent)

    publicada = await _publicar(client, escala, sid, _faixa_da_ana(escala))

    assert publicada.status_code == HTTPStatus.OK, publicada.text
    assert caixa_de_entrada.sent[antes:] == ()


async def test_ligado_publicar_nao_envia_a_conta_desativada_e_o_vinculo_fica(
    client: AsyncClient, escala: Escala, caixa_de_entrada: RecordingEmailSender
) -> None:
    """Issue #259 (ADR 0.0.0036) — desativar a conta corta o acesso e o aviso, e não desliga a
    funcionária: ela segue escalada, e com a conta reativada o aviso volta."""
    dono = auth(escala.base.owner)
    contas = (await client.get(f"{API}/users", headers=dono)).json()
    conta = next(c["id"] for c in contas if c["email"] == "ana@cantina.com")
    minha_escala = f"{API}/units/{escala.unidade}/my-schedule"
    semana = {"first_day": SEGUNDA, "last_day": SEGUNDA}
    await _gravar_aviso(client, escala, ligado=True)
    sid = await criar_escala(client, auth(escala.base.manager), escala.unidade)

    desativada = await client.post(f"{API}/users/{conta}/deactivation", headers=dono)
    assert desativada.status_code == HTTPStatus.OK, desativada.text
    antes = len(caixa_de_entrada.sent)

    publicada = await _publicar(client, escala, sid, _faixa_da_ana(escala))

    assert publicada.status_code == HTTPStatus.OK, publicada.text
    assert caixa_de_entrada.sent[antes:] == ()
    com_token_vivo = await client.get(minha_escala, params=semana, headers=auth(escala.ana))
    assert com_token_vivo.status_code == HTTPStatus.UNAUTHORIZED

    reativada = await client.post(f"{API}/users/{conta}/reactivation", headers=dono)
    assert reativada.status_code == HTTPStatus.OK, reativada.text
    retirada = await client.post(
        f"{API}/units/{escala.unidade}/schedules/{sid}/publications",
        json={
            "expected_version": publicada.json()["summary"]["version"],
            "operations": [{"op": "unassign_employee", "assignment_id": _ids(3)}],
        },
        headers=auth(escala.base.manager),
    )
    assert retirada.status_code == HTTPStatus.OK, retirada.text
    assert [m.to for m in caixa_de_entrada.sent[antes:]] == ["ana@cantina.com"]
