"""Os adapters sem banco: o cardápio provisório e o sorteio do código da mesa."""

import secrets
from decimal import Decimal

import pytest

from restaurant_hub.features.ordering.adapters.out.menu.informed_menu import InformedMenu
from restaurant_hub.features.ordering.adapters.out.security.random_table_code_generator import (
    RandomTableCodeGenerator,
)
from restaurant_hub.features.ordering.application.ports.out.menu import (
    Menu,
    MenuEntry,
    MenuSelection,
)
from restaurant_hub.features.ordering.application.ports.out.table_code_generator import (
    TableCodeGenerator,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    ProductId,
    TenantId,
    UnitId,
)

pytestmark = pytest.mark.unit


def test_l_mn1_o_cardapio_provisorio_devolve_o_informado_na_ordem() -> None:
    menu: Menu = InformedMenu()
    pedidos = (
        MenuSelection(ProductId("p2"), "Suco", Decimal("12.00")),
        MenuSelection(ProductId("p1"), "Moqueca", Decimal("89.90")),
        MenuSelection(ProductId("p2"), "Suco", Decimal("12.00")),
    )

    entradas = menu.entries_for(TenantId("t1"), UnitId("u1"), pedidos)

    suco, moqueca = MenuEntry("Suco", Decimal("12.00")), MenuEntry("Moqueca", Decimal("89.90"))
    assert entradas == (suco, moqueca, suco)
    assert menu.entries_for(TenantId("t1"), UnitId("u1"), ()) == ()


def test_l_tc1_o_codigo_sai_do_sorteio_seguro_com_128_bits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    codes: TableCodeGenerator = RandomTableCodeGenerator()
    assert len({codes.next_code().value for _ in range(200)}) == 200  # noqa: PLR2004

    pedidos: list[int | None] = []

    def token(nbytes: int | None = None) -> str:
        pedidos.append(nbytes)
        return "k" * 22

    monkeypatch.setattr(secrets, "token_urlsafe", token)
    assert codes.next_code().value == "k" * 22
    assert pedidos == [16]
