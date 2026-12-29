"""A nota de compra pela API contra o Postgres: o aceite das issues #352 e #445, e a matriz."""

import asyncio
from http import HTTPStatus
from typing import Any

import pytest
from httpx import AsyncClient, Response

from tests.e2e.features.inventory.test_inventory_flow import (
    _CORPO_403,
    _cadastra,
    _conta,
    _estoque,
    _lanca,
)
from tests.e2e.features.staff.conftest import (
    ADMIN_EMAIL,
    API,
    Cenario,
    auth,
    fazer_login,
)
from tests.fakes.features.inventory.nfe_builder import SUPPLIER, Line, access_key, nfe

pytestmark = pytest.mark.e2e

_FARINHA = Line("FAR-25", "FARINHA DE TRIGO SC 25KG", "SC", "3.0000", "210.00")
_DUAS = nfe(Line(), _FARINHA)


def _notas(unidade: str) -> str:
    return f"{API}/units/{unidade}/invoices"


def _ligacao(
    insumo: str, codigo: str = "TOM-01", venda: str = "CX", fator: str = "20"
) -> dict[str, str]:
    return {
        "supplier_tax_id": SUPPLIER,
        "item_code": codigo,
        "item_unit": venda,
        "ingredient_id": insumo,
        "factor": fator,
    }


def _marca(codigo: str, venda: str, *, marcado: bool = True) -> dict[str, object]:
    return {
        "supplier_tax_id": SUPPLIER,
        "item_code": codigo,
        "item_unit": venda,
        "not_stock": marcado,
    }


async def _liga(client: AsyncClient, cenario: Cenario, unidade: str, corpo: dict[str, str]) -> None:
    resposta = await client.put(
        f"{API}/units/{unidade}/supplier-items", json=corpo, headers=auth(cenario.owner)
    )
    assert resposta.status_code == HTTPStatus.OK, resposta.text


async def _envia(
    client: AsyncClient, cenario: Cenario, xml: str, unidade: str | None = None, sufixo: str = ""
) -> Response:
    return await client.post(
        f"{_notas(unidade or cenario.unidade_a)}{sufixo}",
        content=xml.encode(),
        headers={**auth(cenario.owner), "Content-Type": "application/xml"},
    )


def _erro(resposta: Response) -> tuple[int, str]:
    return resposta.status_code, resposta.json()["code"]


async def test_da_previa_ao_estorno(client: AsyncClient, cenario: Cenario) -> None:
    tomate = await _cadastra(client, cenario)
    farinha = await _cadastra(client, cenario, "Farinha")
    await _liga(client, cenario, cenario.unidade_a, _ligacao(tomate))

    previa = (await _envia(client, cenario, _DUAS, sufixo="/preview")).json()
    assert [(i["item_code"], i["quantity"], i["pending"]) for i in previa["items"]] == [
        ("TOM-01", "40.000", False),
        ("FAR-25", None, True),
    ]
    assert _erro(await _envia(client, cenario, _DUAS)) == (409, "invoice_items_pending")
    assert (await _estoque(client, cenario, cenario.unidade_a))[tomate]["balance"] == "0.000"

    await _liga(client, cenario, cenario.unidade_a, _ligacao(farinha, "FAR-25", "SC", "25"))
    entrada = await _envia(client, cenario, _DUAS)
    assert entrada.status_code == HTTPStatus.CREATED, entrada.text
    nota = entrada.json()
    assert (nota["access_key"], nota["reversed_at"]) == (access_key(), None)
    na_a = await _estoque(client, cenario, cenario.unidade_a)
    assert (na_a[tomate]["balance"], na_a[farinha]["balance"]) == ("40.000", "75.000")

    for unidade in (cenario.unidade_a, cenario.unidade_b):
        assert _erro(await _envia(client, cenario, _DUAS, unidade)) == (
            409,
            "invoice_already_received",
        )
    avulso = await _lanca(client, cenario, tomate, "reversals", {"entry_number": 1})
    assert _erro(avulso) == (409, "entry_belongs_to_invoice")

    estorno = await client.post(
        f"{_notas(cenario.unidade_a)}/{nota['invoice_id']}/reversals",
        json={"note": "unidade errada"},
        headers=auth(cenario.manager),
    )
    assert estorno.status_code == HTTPStatus.CREATED, estorno.text
    na_a = await _estoque(client, cenario, cenario.unidade_a)
    assert (na_a[tomate]["balance"], na_a[farinha]["balance"]) == ("0.000", "0.000")
    lista = await client.get(_notas(cenario.unidade_a), headers=auth(cenario.manager))
    assert lista.json() == [{**estorno.json(), "received_by_name": None, "reversed_by_name": None}]

    # A ligação é da unidade: na outra a mesma nota está pendente até ligar.
    assert _erro(await _envia(client, cenario, _DUAS, cenario.unidade_b)) == (
        409,
        "invoice_items_pending",
    )


async def test_o_item_que_nao_e_estoque_entra_com_a_nota_e_nunca_lanca(
    client: AsyncClient, cenario: Cenario
) -> None:
    """Issue #445: marcar, dar entrada, reencontrar a marca, desfazê-la e ligar a um insumo."""
    tomate = await _cadastra(client, cenario)
    unidade = cenario.unidade_a
    await _liga(client, cenario, unidade, _ligacao(tomate))

    async def marca(marcado: bool) -> None:
        resposta = await client.put(
            f"{API}/units/{unidade}/supplier-items/not-stock",
            json=_marca("FAR-25", "SC", marcado=marcado),
            headers=auth(cenario.manager),
        )
        assert resposta.status_code == HTTPStatus.OK, resposta.text

    async def farinha_na_previa(numero: int) -> tuple[object, ...]:
        nota = nfe(Line(), _FARINHA, number=numero)
        item = (await _envia(client, cenario, nota, sufixo="/preview")).json()["items"][1]
        return item["not_stock"], item["pending"], item["quantity"]

    await marca(True)
    entrada = await _envia(client, cenario, _DUAS)
    assert entrada.status_code == HTTPStatus.CREATED, entrada.text
    fora = entrada.json()["not_stock_items"]
    assert [(i["item_number"], i["item_code"], i["total"]) for i in fora] == [
        (2, "FAR-25", "210.00")
    ]
    saldos = await _estoque(client, cenario, unidade)
    assert {id_: linha["balance"] for id_, linha in saldos.items()} == {tomate: "40.000"}
    assert await farinha_na_previa(2) == (True, False, None)

    await marca(False)
    assert await farinha_na_previa(2) == (False, True, None)

    farinha = await _cadastra(client, cenario, "Farinha")
    await marca(True)
    await _liga(client, cenario, unidade, _ligacao(farinha, "FAR-25", "SC", "25"))
    assert await farinha_na_previa(2) == (False, False, "75.000")
    lista = await client.get(_notas(unidade), headers=auth(cenario.manager))
    assert [n["not_stock_items"] for n in lista.json()] == [fora]


async def test_envios_simultaneos_da_mesma_nota_dao_uma_entrada(
    client: AsyncClient, cenario: Cenario
) -> None:
    tomate = await _cadastra(client, cenario)
    for unidade in (cenario.unidade_a, cenario.unidade_b):
        await _liga(client, cenario, unidade, _ligacao(tomate))

    respostas = await asyncio.gather(
        *(
            _envia(client, cenario, nfe(), unidade)
            for unidade in (cenario.unidade_a, cenario.unidade_b) * 4
        )
    )

    assert sorted(r.status_code for r in respostas) == [201] + [409] * 7
    saldos = [
        (await _estoque(client, cenario, unidade))[tomate]["balance"]
        for unidade in (cenario.unidade_a, cenario.unidade_b)
    ]
    assert sorted(saldos) == ["0.000", "40.000"]


async def test_contagem_depois_da_nota_impede_o_estorno(
    client: AsyncClient, cenario: Cenario
) -> None:
    tomate = await _cadastra(client, cenario)
    await _liga(client, cenario, cenario.unidade_a, _ligacao(tomate))
    nota = (await _envia(client, cenario, nfe())).json()
    await _lanca(client, cenario, tomate, "counts", {"counted_quantity": "39"})

    recusa = await client.post(
        f"{_notas(cenario.unidade_a)}/{nota['invoice_id']}/reversals",
        json={},
        headers=auth(cenario.manager),
    )

    assert _erro(recusa) == (409, "invoice_precedes_count")
    assert (await _estoque(client, cenario, cenario.unidade_a))[tomate]["balance"] == "39.000"


async def test_xml_hostil_nao_passa(client: AsyncClient, cenario: Cenario) -> None:
    """Entidade externa, expansão e tamanho; e a resposta não devolve nada do arquivo."""
    externa = nfe(
        Line(description="MARCA"), prolog='<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]>'
    ).replace("MARCA", "&e;")
    bomba = nfe(
        Line(description="MARCA"),
        prolog='<!DOCTYPE x [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;">]>',
    ).replace("MARCA", "&b;")

    for sufixo in ("", "/preview"):
        for hostil in (externa, bomba, "nota"):
            resposta = await _envia(client, cenario, hostil, sufixo=sufixo)
            assert _erro(resposta) == (422, "unreadable_invoice")
            assert "root:" not in resposta.text
        grande = await _envia(client, cenario, nfe() + " " * 1024 * 1024, sufixo=sufixo)
        assert _erro(grande) == (413, "invoice_too_large")


async def test_matriz_papel_por_rota(client: AsyncClient, cenario: Cenario) -> None:
    """Dono e gerente na unidade deles, como no resto do estoque (ADR 9.2.0002)."""
    admin = await fazer_login(client, ADMIN_EMAIL)
    unidade = cenario.unidade_a
    tomate = await _cadastra(client, cenario)
    await _liga(client, cenario, unidade, _ligacao(tomate))
    atores: dict[str, tuple[dict[str, Any], bool]] = {
        "dono": (cenario.owner, True),
        "gerente da unidade": (await _conta(client, cenario, "manager", unidade), True),
        "gerente de outra": (await _conta(client, cenario, "manager", cenario.unidade_b), False),
        "rh": (await _conta(client, cenario, "hr", unidade), False),
        "funcionario": (await _conta(client, cenario, "employee", unidade), False),
        "admin": (admin, False),
    }

    for numero, (ator, (tokens, alcanca)) in enumerate(atores.items(), start=1):
        semente = await _envia(client, cenario, nfe(number=numero))
        assert semente.status_code == HTTPStatus.CREATED, semente.text
        nova = nfe(number=100 + numero).encode()
        rotas: list[tuple[str, str, dict[str, Any], HTTPStatus]] = [
            ("POST", f"{_notas(unidade)}/preview", {"content": nova}, HTTPStatus.OK),
            ("POST", _notas(unidade), {"content": nova}, HTTPStatus.CREATED),
            ("GET", _notas(unidade), {}, HTTPStatus.OK),
            (
                "POST",
                f"{_notas(unidade)}/{semente.json()['invoice_id']}/reversals",
                {"json": {}},
                HTTPStatus.CREATED,
            ),
            (
                "PUT",
                f"{API}/units/{unidade}/supplier-items",
                {"json": _ligacao(tomate)},
                HTTPStatus.OK,
            ),
            (
                "PUT",
                f"{API}/units/{unidade}/supplier-items/not-stock",
                {"json": _marca("FRETE", "UN")},
                HTTPStatus.OK,
            ),
        ]
        for metodo, caminho, corpo, sucesso in rotas:
            resposta = await client.request(metodo, caminho, headers=auth(tokens), **corpo)
            caso = f"{ator}: {metodo} {caminho} -> {resposta.status_code} {resposta.text}"
            assert resposta.status_code == (sucesso if alcanca else HTTPStatus.FORBIDDEN), caso
            if not alcanca:
                assert resposta.json() == _CORPO_403, caso
