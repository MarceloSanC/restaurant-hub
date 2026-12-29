"""Fixtures dos e2e de ordering: o cenário de staff e um cardápio, pela API, contra o Postgres."""

from dataclasses import dataclass
from typing import Any

import pytest
from httpx import AsyncClient

from tests.e2e.features.staff.conftest import (
    API,
    Cenario,
    admin_semeado,
    app_e2e,
    auth,
    caixa_de_entrada,
    cenario,
    client,
    settings_e2e,
)

__all__ = [
    "admin_semeado",
    "app_e2e",
    "caixa_de_entrada",
    "cenario",
    "client",
    "settings_e2e",
]


@dataclass(frozen=True)
class Cardapio:
    """Os dois produtos à venda, na forma de um item do pedido."""

    moqueca: dict[str, Any]
    agua: dict[str, Any]


async def por_a_venda(client: AsyncClient, tokens: dict[str, Any], nome: str, preco: str) -> str:
    """Cadastra o produto e o põe no cardápio do restaurante; devolve o id dele."""
    produto = await client.post(f"{API}/products", json={"name": nome}, headers=auth(tokens))
    assert produto.is_success, produto.text
    product_id: str = produto.json()["id"]
    resposta = await client.put(
        f"{API}/menu/items/{product_id}",
        json={
            "price": preco,
            "description": None,
            "position": 0,
            "on_menu": True,
            "expected_version": 0,
        },
        headers=auth(tokens),
    )
    assert resposta.is_success, resposta.text
    return product_id


@pytest.fixture
async def cardapio(client: AsyncClient, cenario: Cenario) -> Cardapio:
    moqueca = await por_a_venda(client, cenario.owner, "Moqueca", "89.90")
    agua = await por_a_venda(client, cenario.owner, "Água", "5.00")
    return Cardapio({"product_id": moqueca, "quantity": 2}, {"product_id": agua, "quantity": 1})
