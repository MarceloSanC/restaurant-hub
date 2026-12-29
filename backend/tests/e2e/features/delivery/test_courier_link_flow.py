"""O entregador pelo link, sem login, pela API contra o Postgres: o aceite da issue #407."""

import asyncio
import logging
from collections import Counter
from datetime import date
from http import HTTPStatus
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import Engine, text

from restaurant_hub.shared.infrastructure.config.settings import Settings
from restaurant_hub.shared.infrastructure.http.app import create_app
from tests.e2e.features.staff.conftest import (
    ADMIN_EMAIL,
    API,
    SENHA_PADRAO,
    Cenario,
    auth,
    fazer_login,
)

pytestmark = pytest.mark.e2e

_ENTREGUE = {"outcome": "delivered"}
_AUSENTE = {"outcome": "not_delivered", "reason": "customer_absent"}
_CLIENTE = {
    "customer_name": "Maria Souza",
    "address": "Rua das Flores, 10",
    "customer_phone": "(11) 98888-7777",
    "amount_due": "45.90",
    "note": "Portão azul",
}
_DO_CLIENTE = ("Maria Souza", "Flores", "98888", "Portão")
_TABELAS_COM_O_LINK = ("courier_links", "delivery_runs", "delivery_run_stops", "deliveries")


async def _equipe(
    client: AsyncClient, cenario: Cenario, metodo: str, caminho: str, corpo: object = None
) -> Any:  # noqa: ANN401 — o JSON da resposta
    """Uma ação do dono na unidade A, que tem de dar certo."""
    resposta = await client.request(
        metodo,
        f"{API}/units/{cenario.unidade_a}/{caminho}",
        json=corpo,
        headers=auth(cenario.owner),
    )
    assert resposta.is_success, f"{metodo} {caminho}: {resposta.status_code} {resposta.text}"
    return resposta.json() if resposta.content else None


async def _saida(
    client: AsyncClient, cenario: Cenario, *, paradas: int = 2, na_rua: bool = True
) -> tuple[str, list[str]]:
    """O caminho de uma saída nova e as entregas dela, na ordem."""
    entregador = await _equipe(
        client, cenario, "POST", "couriers", {"name": "João", "phone": "11 97777-6666"}
    )
    entregas = [
        (await _equipe(client, cenario, "POST", "deliveries", _CLIENTE))["delivery_id"]
        for _ in range(paradas)
    ]
    corpo = {
        "courier_id": entregador["courier_id"],
        "stops": [{"delivery_id": e, "expected_version": 1} for e in entregas],
    }
    saida = f"runs/{(await _equipe(client, cenario, 'POST', 'runs', corpo))['run_id']}"
    if na_rua:
        await _equipe(client, cenario, "POST", f"{saida}/departure", {"expected_version": 1})
    return saida, entregas


async def _link(client: AsyncClient, cenario: Cenario, saida: str) -> str:
    return str((await _equipe(client, cenario, "POST", f"{saida}/courier-link"))["courier_token"])


async def _ve(client: AsyncClient, link: str) -> Response:
    return await client.get(f"{API}/courier-run", headers={"Courier-Token": link})


async def _marca(
    client: AsyncClient, link: str, entrega: str, corpo: dict[str, str] | None = None
) -> Response:
    return await client.put(
        f"{API}/courier-run/stops/{entrega}/outcome",
        json=corpo or _ENTREGUE,
        headers={"Courier-Token": link},
    )


async def test_do_link_gerado_a_saida_encerrada(
    client: AsyncClient, cenario: Cenario, engine: Engine, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        saida, (um, dois) = await _saida(client, cenario, na_rua=False)
        nenhum = await _equipe(client, cenario, "GET", f"{saida}/courier-link")
        link = await _link(client, cenario, saida)
        vigente = await _equipe(client, cenario, "GET", f"{saida}/courier-link")
        montando = await _ve(client, link)
        cedo = await _marca(client, link, um)
        await _equipe(client, cenario, "POST", f"{saida}/departure", {"expected_version": 1})
        na_rua = await _ve(client, link)
        primeira = await _marca(client, link, um, _AUSENTE)
        ultima = await _marca(client, link, dois)
        reenvio = await _marca(client, link, dois)
        depois = [await _ve(client, link), await _marca(client, link, dois, _AUSENTE)]
        lida = await _equipe(client, cenario, "GET", saida)

    assert nenhum == {"issued_at": None}
    assert vigente["issued_at"] is not None
    assert montando.json()["status"] == "planned"
    assert (cedo.status_code, cedo.json()["code"]) == (409, "invalid_run_status")
    paradas = na_rua.json()["stops"]
    assert [p["delivery_id"] for p in paradas] == [um, dois]
    assert paradas[0]["customer"] == {
        "name": "Maria Souza",
        "address": "Rua das Flores, 10",
        "phone": "(11) 98888-7777",
    }
    assert (paradas[0]["amount_due"], paradas[0]["note"]) == ("45.90", "Portão azul")
    assert (primeira.status_code, primeira.json()["run_finished"]) == (HTTPStatus.OK, False)
    assert (ultima.status_code, ultima.json()["run_finished"]) == (HTTPStatus.OK, True)
    assert reenvio.json() == ultima.json()
    assert lida["status"] == "finished"
    assert [(p["outcome"], p["settled_by"]) for p in lida["stops"]] == [
        ("not_delivered", "courier_link"),
        ("delivered", "courier_link"),
    ]
    # Encerrada a saída, nenhum dado do cliente sai mais por ele.
    assert {r.status_code for r in depois} == {HTTPStatus.NOT_FOUND}
    for resposta in (primeira, ultima, reenvio, *depois):
        assert not any(dado in resposta.text for dado in _DO_CLIENTE)
    for resposta in (montando, cedo, na_rua, primeira, ultima, reenvio, *depois):
        assert resposta.headers["cache-control"] == "no-store"
        assert link not in resposta.text
        assert cenario.restaurante_id not in resposta.text
        assert cenario.unidade_a not in resposta.text
    # O valor não está no log nem no banco.
    assert caplog.records
    assert link not in caplog.text
    assert not any(dado in caplog.text for dado in _DO_CLIENTE)
    with engine.connect() as conexao:
        for tabela in _TABELAS_COM_O_LINK:
            linhas = conexao.execute(text(f"SELECT {tabela}::text FROM {tabela}")).scalars().all()
            assert linhas, tabela
            assert not any(link in linha for linha in linhas)


async def test_link_trocado_revogado_cancelado_ou_inventado_respondem_igual(
    client: AsyncClient, cenario: Cenario
) -> None:
    trocada, (entrega, _) = await _saida(client, cenario)
    antigo = await _link(client, cenario, trocada)
    novo = await _link(client, cenario, trocada)
    revogada, _ = await _saida(client, cenario)
    revogado = await _link(client, cenario, revogada)
    for _vez in range(2):
        await _equipe(client, cenario, "DELETE", f"{revogada}/courier-link")
    desistida, _ = await _saida(client, cenario, na_rua=False)
    cancelado = await _link(client, cenario, desistida)
    await _equipe(client, cenario, "POST", f"{desistida}/cancellation", {"expected_version": 1})

    recusas = []
    for link in (antigo, revogado, cancelado, "n" * 43, "", cenario.owner["access_token"]):
        recusas += [await _ve(client, link), await _marca(client, link, entrega)]

    assert {r.status_code for r in recusas} == {HTTPStatus.NOT_FOUND}
    assert len({r.text for r in recusas}) == 1
    assert recusas[0].json()["code"] == "courier_link_not_available"
    assert (await _ve(client, novo)).status_code == HTTPStatus.OK
    sem_link = await client.post(
        f"{API}/units/{cenario.unidade_a}/{desistida}/courier-link", headers=auth(cenario.owner)
    )
    assert (sem_link.status_code, sem_link.json()["code"]) == (409, "run_already_closed")


async def test_o_link_de_uma_saida_nao_alcanca_a_outra(
    client: AsyncClient, cenario: Cenario
) -> None:
    uma, _ = await _saida(client, cenario)
    outra, (alheia, _) = await _saida(client, cenario)
    link = await _link(client, cenario, uma)

    vistas = [p["delivery_id"] for p in (await _ve(client, link)).json()["stops"]]
    recusa = await _marca(client, link, alheia)

    assert alheia not in vistas
    assert (recusa.status_code, recusa.json()["code"]) == (404, "delivery_not_in_run")
    assert [p["outcome"] for p in (await _equipe(client, cenario, "GET", outra))["stops"]] == [
        None,
        None,
    ]


async def test_o_mesmo_envio_repetido_ao_mesmo_tempo_da_um_desfecho(
    client: AsyncClient, cenario: Cenario
) -> None:
    saida, (entrega,) = await _saida(client, cenario, paradas=1)
    link = await _link(client, cenario, saida)

    respostas = await asyncio.gather(*(_marca(client, link, entrega) for _ in range(8)))

    assert {r.status_code for r in respostas} == {HTTPStatus.OK}, [r.text for r in respostas]
    assert len({r.text for r in respostas}) == 1
    lida = await _equipe(client, cenario, "GET", saida)
    # Criada, saiu, encerrada: uma gravação de desfecho.
    assert (lida["version"], lida["status"]) == (3, "finished")


async def test_o_link_e_a_equipe_ao_mesmo_tempo_dao_um_desfecho_so(
    client: AsyncClient, cenario: Cenario
) -> None:
    """Desfechos opostos, várias vezes: vence um, e a parada, a entrega e as respostas concordam."""
    for _ in range(5):
        saida, (entrega, _outra) = await _saida(client, cenario)
        link = await _link(client, cenario, saida)
        pelo_link, pela_equipe = await asyncio.gather(
            _marca(client, link, entrega, _AUSENTE),
            client.post(
                f"{API}/units/{cenario.unidade_a}/{saida}/stops/{entrega}/completion",
                headers=auth(cenario.owner),
            ),
        )

        parada = (await _equipe(client, cenario, "GET", saida))["stops"][0]
        venceu_o_link = pelo_link.status_code == HTTPStatus.OK
        codigos = sorted([pelo_link.status_code, pela_equipe.status_code])
        assert codigos == [HTTPStatus.OK, HTTPStatus.CONFLICT], (pelo_link.text, pela_equipe.text)
        esperado = ("not_delivered", "courier_link") if venceu_o_link else ("delivered", "team")
        assert (parada["outcome"], parada["settled_by"]) == esperado
        assert parada["delivery"]["status"] == esperado[0]


async def test_a_troca_simultanea_deixa_um_link_valendo(
    client: AsyncClient, cenario: Cenario
) -> None:
    saida, _ = await _saida(client, cenario)

    links = await asyncio.gather(*(_link(client, cenario, saida) for _ in range(6)))

    estados = [(await _ve(client, link)).status_code for link in links]
    assert Counter(estados) == {HTTPStatus.OK: 1, HTTPStatus.NOT_FOUND: 5}


async def _conta(client: AsyncClient, cenario: Cenario, papel: str, unidade: str) -> dict[str, Any]:
    email = f"{papel}-{unidade[:8]}@cantina.com"
    resposta = await client.post(
        f"{API}/users",
        json={"email": email, "password": SENHA_PADRAO, "role": papel, "unit_ids": [unidade]},
        headers=auth(cenario.owner),
    )
    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
    return await fazer_login(client, email)


async def test_matriz_papel_por_rota(client: AsyncClient, cenario: Cenario) -> None:
    """Gera, vê e revoga quem monta a saída: dono e gerente na unidade deles."""
    unidade = cenario.unidade_a
    atores: dict[str, tuple[dict[str, Any], bool]] = {
        "dono": (cenario.owner, True),
        "gerente da unidade": (await _conta(client, cenario, "manager", unidade), True),
        "gerente de outra": (await _conta(client, cenario, "manager", cenario.unidade_b), False),
        "rh": (await _conta(client, cenario, "hr", unidade), False),
        "funcionario": (await _conta(client, cenario, "employee", unidade), False),
        "admin": (await fazer_login(client, ADMIN_EMAIL), False),
    }
    saida, _ = await _saida(client, cenario)
    caminho = f"{API}/units/{unidade}/{saida}/courier-link"
    rotas = {
        "POST": HTTPStatus.CREATED,
        "GET": HTTPStatus.OK,
        "DELETE": HTTPStatus.NO_CONTENT,
    }

    for ator, (tokens, alcanca) in atores.items():
        for metodo, sucesso in rotas.items():
            resposta = await client.request(metodo, caminho, headers=auth(tokens))
            caso = f"{ator}: {metodo} -> {resposta.status_code} {resposta.text}"
            assert resposta.status_code == (sucesso if alcanca else HTTPStatus.FORBIDDEN), caso


async def test_o_suspenso_encerra_pelo_link_o_que_ja_esta_na_rua(
    cenario: Cenario, engine: Engine, settings_e2e: Settings, client: AsyncClient
) -> None:
    """A equipe do suspenso não grava, nem gera link; o entregador termina a volta."""
    saida, (um, dois) = await _saida(client, cenario)
    link = await _link(client, cenario, saida)
    with engine.begin() as conexao:
        conexao.execute(
            text("INSERT INTO subscriptions VALUES (:t, NULL, :dia, 1, NULL)"),
            {"t": cenario.restaurante_id, "dia": date(2026, 1, 31)},
        )
    app = create_app(settings_e2e.model_copy(update={"billing_blocks_writes": True}))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as c:
        base = f"{API}/units/{cenario.unidade_a}/{saida}"
        da_equipe = [
            await c.request(metodo, f"{base}/{caminho}", headers=auth(cenario.owner))
            for metodo, caminho in (
                ("POST", "courier-link"),
                ("DELETE", "courier-link"),
                ("POST", f"stops/{um}/completion"),
            )
        ]
        pelo_link = [await _marca(c, link, um), await _marca(c, link, dois, _AUSENTE)]
        lida = await c.get(base, headers=auth(cenario.owner))

    assert {(r.status_code, r.json()["code"]) for r in da_equipe} == {
        (HTTPStatus.FORBIDDEN, "subscription_read_only")
    }
    assert [r.status_code for r in pelo_link] == [HTTPStatus.OK, HTTPStatus.OK]
    assert lida.json()["status"] == "finished"


async def test_o_limite_por_origem(engine: Engine, settings_e2e: Settings) -> None:
    """O da saída é medido no use case; aqui, que a configuração chega à borda de verdade."""
    app = create_app(settings_e2e.model_copy(update={"courier_link_refused_limit": 5}))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as um:
        respostas = [await _ve(um, "n" * 43) for _ in range(7)]
    vizinho = ASGITransport(app=app, client=("203.0.113.9", 1))
    async with AsyncClient(transport=vizinho, base_url="http://testserver") as outro:
        do_vizinho = await _ve(outro, "n" * 43)

    # Na virada do minuto a contagem recomeça, então só o excesso é certo.
    contagem = Counter(r.status_code for r in respostas)
    assert contagem[HTTPStatus.TOO_MANY_REQUESTS] in {1, 2}, contagem
    recusada = next(r for r in respostas if r.status_code == HTTPStatus.TOO_MANY_REQUESTS)
    assert 1 <= int(recusada.headers["retry-after"]) <= 60  # noqa: PLR2004
    assert do_vizinho.status_code == HTTPStatus.NOT_FOUND
