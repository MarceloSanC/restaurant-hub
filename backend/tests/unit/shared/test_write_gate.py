"""A porta da escrita sozinha: o método decide, e o que não é leitura conhecida é escrita."""

from http import HTTPStatus

import pytest
from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient

from restaurant_hub.shared.infrastructure.http.write_gate import WriteGate

pytestmark = pytest.mark.unit

_LEITURAS = ("GET", "HEAD", "OPTIONS")
_ESCRITAS = ("POST", "PUT", "PATCH", "DELETE", "MKCOL")


class _Recusa(Exception):
    pass


class _ContaMorta(Exception):
    pass


def _client(
    perguntados: list[str],
    tenant_id: str | None = "t1",
    *,
    grava: bool = True,
    conta_viva: bool = True,
) -> TestClient:
    def accepts_writes(tenant_id: str) -> bool:
        perguntados.append(tenant_id)
        return grava

    def confirm_account(request: Request) -> None:
        perguntados.append("conta")
        if not conta_viva:
            raise _ContaMorta

    gate = WriteGate(
        tenant_of=lambda request: tenant_id,
        accepts_writes=accepts_writes,
        confirm_account=confirm_account,
        refusal=_Recusa,
    )
    app = FastAPI(dependencies=[Depends(gate)])

    @app.api_route("/coisas/{id}", methods=[*_LEITURAS, *_ESCRITAS])
    def coisa(id: str) -> None: ...

    return TestClient(app)


@pytest.mark.parametrize("metodo", _LEITURAS)
def test_consultar_nao_pergunta_nada(metodo: str) -> None:
    perguntados: list[str] = []

    assert _client(perguntados).request(metodo, "/coisas/1").status_code == HTTPStatus.OK
    assert perguntados == []


@pytest.mark.parametrize("metodo", _ESCRITAS)
def test_toda_escrita_pergunta_pelo_restaurante_do_token(metodo: str) -> None:
    perguntados: list[str] = []

    assert _client(perguntados).request(metodo, "/coisas/1").status_code == HTTPStatus.OK
    assert perguntados == ["t1"]


def test_conta_sem_restaurante_passa_sem_perguntar() -> None:
    perguntados: list[str] = []

    assert _client(perguntados, None).post("/coisas/1").status_code == HTTPStatus.OK
    assert perguntados == []


def test_a_conta_so_e_relida_para_recusar() -> None:
    """Quem não vale mais recebe o erro da conta, não o da assinatura (ADR 0.0.0036)."""
    perguntados: list[str] = []

    with pytest.raises(_Recusa):
        _client(perguntados, grava=False).post("/coisas/1")
    with pytest.raises(_ContaMorta):
        _client(perguntados, grava=False, conta_viva=False).post("/coisas/1")
    assert perguntados == ["t1", "conta"] * 2
