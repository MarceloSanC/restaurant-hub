"""A baixa pela venda do dia, pela API contra o Postgres: o aceite da issue #383."""

import asyncio
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Any

import pytest
from httpx import AsyncClient, Response

from tests.e2e.features.identity.conftest import login_do_dono
from tests.e2e.features.inventory.test_inventory_flow import _cadastra, _conta, _estoque, _lanca
from tests.e2e.features.inventory.test_recipes_flow import _grava
from tests.e2e.features.staff.conftest import ADMIN_EMAIL, API, Cenario, auth, fazer_login
from tests.fakes.shared.recording_email_sender import RecordingEmailSender

pytestmark = pytest.mark.e2e

_CORPO_403 = {"detail": "acesso negado", "type": "forbidden"}
# Dois dias atrás: já acabou em qualquer fuso, e as contagens do teste são todas posteriores.
DIA = (datetime.now(UTC) - timedelta(days=2)).date()


async def _prato(client: AsyncClient, cenario: Cenario, nome: str, codigo: str) -> str:
    resposta = await client.post(
        f"{API}/products", json={"name": nome, "pos_code": codigo}, headers=auth(cenario.owner)
    )
    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
    return str(resposta.json()["id"])


async def _importa(client: AsyncClient, cenario: Cenario, *vendas: tuple[str, str]) -> None:
    """Envia a planilha do dia, com os pares (código, quantidade vendida)."""
    linhas = [f"{DIA:%d/%m/%Y};{c};Prato {c};{q};10,00" for c, q in vendas]
    resposta = await client.post(
        f"{API}/units/{cenario.unidade_a}/sales/imports",
        content="\r\n".join(("dia;codigo;nome;quantidade;valor_total", *linhas, "")).encode(),
        headers={**auth(cenario.manager), "Content-Type": "text/csv"},
    )
    assert resposta.is_success, resposta.text


async def _baixa(client: AsyncClient, tokens: dict[str, Any], unidade: str) -> Response:
    return await client.put(f"{API}/units/{unidade}/sales-depletions/{DIA}", headers=auth(tokens))


async def _consulta(client: AsyncClient, tokens: dict[str, Any], unidade: str) -> Response:
    return await client.get(f"{API}/units/{unidade}/sales-depletions/{DIA}", headers=auth(tokens))


async def _saldos(client: AsyncClient, cenario: Cenario) -> dict[str, str]:
    estoque = await _estoque(client, cenario, cenario.unidade_a)
    return {item["name"]: item["balance"] for item in estoque.values()}


async def test_da_venda_importada_ao_saldo_baixado(client: AsyncClient, cenario: Cenario) -> None:
    gerente, unidade = cenario.manager, cenario.unidade_a
    peixe = await _cadastra(client, cenario, "Peixe")
    sal = await _cadastra(client, cenario, "Sal", "g")
    moqueca = await _prato(client, cenario, "Moqueca", "10")
    suco = await _prato(client, cenario, "Suco", "20")
    await _grava(client, gerente, moqueca, {peixe: "0.35", sal: "5"})
    await _lanca(client, cenario, sal, "receipts", {"quantity": "1000"})

    sem_venda = await _baixa(client, gerente, unidade)
    assert (sem_venda.status_code, sem_venda.json()["code"]) == (404, "sales_day_not_imported")

    await _importa(client, cenario, ("10", "3,5"), ("20", "2"), ("99", "1"))
    previa = (await _consulta(client, gerente, unidade)).json()
    assert (previa["up_to_date"], previa["depleted_at"]) == (False, None)

    feita = await _baixa(client, gerente, unidade)
    assert feita.status_code == HTTPStatus.OK, feita.text
    corpo = feita.json()
    assert [
        (i["name"], i["consumed"], i["depleted"], i["balance"], i["negative"], i["counted"])
        for i in corpo["ingredients"]
    ] == [
        ("Peixe", "1.225", "1.225", "-1.225", True, False),
        # 17,5 g: o meio vai para o par.
        ("Sal", "18", "18", "982", False, False),
    ]
    assert [
        (i["product_code"], i["quantity"], i["reason"], i["product_id"])
        for i in corpo["not_depleted"]
    ] == [("20", "2.000", "no_recipe", suco), ("99", "1.000", "no_product", None)]
    assert corpo["up_to_date"]

    historico = await client.get(
        f"{API}/units/{unidade}/stock/{peixe}/entries", headers=auth(gerente)
    )
    (venda,) = historico.json()
    assert (venda["kind"], venda["delta"], venda["sales_day"]) == ("sale", "-1.225", str(DIA))
    avulso = await _lanca(client, cenario, peixe, "reversals", {"entry_number": 1})
    assert (avulso.status_code, avulso.json()["code"]) == (409, "entry_belongs_to_sales_day")

    # A ficha muda: a baixa feita fica, e a consulta diz que falta refazer.
    await _grava(client, gerente, moqueca, {peixe: "0.3"}, versao=1)
    assert (await _saldos(client, cenario)) == {"Peixe": "-1.225", "Sal": "982"}
    assert (await _consulta(client, gerente, unidade)).json()["up_to_date"] is False
    refeita = (await _baixa(client, gerente, unidade)).json()
    assert (await _saldos(client, cenario)) == {"Peixe": "-1.050", "Sal": "1000"}
    assert refeita["recipes_as_of"] > corpo["recipes_as_of"]
    nome = await client.put(f"{API}/me/name", json={"name": "Gina"}, headers=auth(gerente))
    assert nome.status_code == HTTPStatus.NO_CONTENT, nome.text
    lida = (await _consulta(client, gerente, unidade)).json()
    # Só a consulta diz o nome de quem baixou, e diz o de agora (ADR 0.0.0039 §5).
    assert {**lida, "recipes_as_of": None} == {
        **refeita,
        "recipes_as_of": None,
        "depleted_by_name": "Gina",
    }


async def test_pedidos_simultaneos_do_mesmo_dia_baixam_uma_vez(
    client: AsyncClient, cenario: Cenario
) -> None:
    peixe = await _cadastra(client, cenario, "Peixe")
    moqueca = await _prato(client, cenario, "Moqueca", "10")
    await _grava(client, cenario.owner, moqueca, {peixe: "0.35"})

    for vendidos, saldo in (("2", "-0.700"), ("4", "-1.400")):
        await _importa(client, cenario, ("10", vendidos))
        respostas = await asyncio.gather(
            *(_baixa(client, cenario.manager, cenario.unidade_a) for _ in range(8))
        )
        assert {r.status_code for r in respostas} == {HTTPStatus.OK}
        assert {r.json()["ingredients"][0]["balance"] for r in respostas} == {saldo}
        assert await _saldos(client, cenario) == {"Peixe": saldo}


async def test_a_contagem_depois_do_dia_nao_e_corrigida_de_novo(
    client: AsyncClient, cenario: Cenario
) -> None:
    peixe = await _cadastra(client, cenario, "Peixe")
    sal = await _cadastra(client, cenario, "Sal", "g")
    moqueca = await _prato(client, cenario, "Moqueca", "10")
    await _grava(client, cenario.owner, moqueca, {peixe: "0.5", sal: "5"})
    # Contado antes de baixar, mas depois de o dia acabar: a prateleira já não tinha o consumo.
    await _lanca(client, cenario, sal, "counts", {"counted_quantity": "800"})
    await _importa(client, cenario, ("10", "4"))
    await _baixa(client, cenario.manager, cenario.unidade_a)
    assert await _saldos(client, cenario) == {"Peixe": "-2.000", "Sal": "800"}

    await _lanca(client, cenario, peixe, "counts", {"counted_quantity": "7"})
    await _importa(client, cenario, ("10", "6"))
    refeita = (await _baixa(client, cenario.manager, cenario.unidade_a)).json()

    assert await _saldos(client, cenario) == {"Peixe": "7.000", "Sal": "800"}
    assert [
        (i["name"], i["consumed"], i["depleted"], i["counted"]) for i in refeita["ingredients"]
    ] == [("Peixe", "3.000", "2.000", True), ("Sal", "30", "0", True)]


async def test_unidade_de_outro_restaurante_e_recusada_como_a_que_nao_existe(
    client: AsyncClient, cenario: Cenario, caixa_de_entrada: RecordingEmailSender
) -> None:
    await _importa(client, cenario, ("10", "1"))
    admin = await fazer_login(client, ADMIN_EMAIL)
    criado = await client.post(
        f"{API}/restaurants",
        json={"name": "Outro Restaurante", "owner": {"email": "dono@outro.com"}},
        headers=auth(admin),
    )
    assert criado.status_code == HTTPStatus.CREATED, criado.text
    outro = await login_do_dono(client, caixa_de_entrada, "dono@outro.com")

    for acao in (_baixa, _consulta):
        for unidade in (cenario.unidade_a, "nao-existe"):
            resposta = await acao(client, outro, unidade)
            assert (resposta.status_code, resposta.json()) == (HTTPStatus.FORBIDDEN, _CORPO_403)


async def test_matriz_papel_por_rota(client: AsyncClient, cenario: Cenario) -> None:
    """Dono, e gerente da unidade; gerente de outra, RH, funcionário e admin sem acesso."""
    await _importa(client, cenario, ("10", "1"))
    admin = await fazer_login(client, ADMIN_EMAIL)
    como_dono = await client.post(
        f"{API}/auth/impersonation",
        json={"restaurant_id": cenario.restaurante_id},
        headers=auth(admin),
    )
    assert como_dono.status_code == HTTPStatus.OK, como_dono.text
    a, b = cenario.unidade_a, cenario.unidade_b
    atores: dict[str, tuple[dict[str, Any], bool]] = {
        "dono": (cenario.owner, True),
        "gerente": (cenario.manager, True),
        "gerente de outra unidade": (await _conta(client, cenario, "manager", b), False),
        "rh": (await _conta(client, cenario, "hr", a), False),
        "funcionario": (await _conta(client, cenario, "employee", a), False),
        "admin": (admin, False),
        "admin como dono": (como_dono.json(), True),
    }

    for ator, (tokens, permitido) in atores.items():
        for acao in (_baixa, _consulta):
            resposta = await acao(client, tokens, a)
            esperado = HTTPStatus.OK if permitido else HTTPStatus.FORBIDDEN
            assert resposta.status_code == esperado, (ator, resposta.text)
            if not permitido:
                assert resposta.json() == _CORPO_403, ator
