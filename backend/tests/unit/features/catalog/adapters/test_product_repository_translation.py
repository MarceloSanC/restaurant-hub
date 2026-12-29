"""A tradução de constraint dos repositórios Postgres: só a que tem significado de negócio."""

from types import SimpleNamespace

import pytest
from sqlalchemy.exc import IntegrityError

from restaurant_hub.features.catalog.adapters.out.postgres import menu_repository
from restaurant_hub.features.catalog.adapters.out.postgres.product_repository import _translate
from restaurant_hub.features.catalog.application.errors import (
    PosCodeAlreadyUsedError,
    ProductAlreadyExistsError,
    ProductNotFoundError,
)
from restaurant_hub.features.catalog.domain.entities.product import Product
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId, TenantId
from restaurant_hub.features.catalog.domain.value_objects.pos_code import PosCode

pytestmark = pytest.mark.unit

_PRODUTO = Product(ProductId("p1"), TenantId("t1"), "Moqueca", pos_code=PosCode("001"))


class _ErroDoDriver(Exception):
    def __init__(self, constraint: str | None) -> None:
        super().__init__("o texto cita uq_products_tenant_pos_code e não decide nada")
        self.diag = SimpleNamespace(constraint_name=constraint)


@pytest.mark.parametrize(
    ("constraint", "esperado", "valor"),
    [
        ("uq_products_tenant_pos_code", PosCodeAlreadyUsedError, "'001'"),
        ("pk_products", ProductAlreadyExistsError, "'p1'"),
    ],
)
def test_constraint_de_negocio_vira_erro_tipado(
    constraint: str, esperado: type[Exception], valor: str
) -> None:
    traduzido = _translate(IntegrityError("", {}, _ErroDoDriver(constraint)), _PRODUTO)
    assert type(traduzido) is esperado
    assert valor in str(traduzido)


@pytest.mark.parametrize("constraint", ["ck_products_version_positive", None])
def test_as_demais_sobem_intactas(constraint: str | None) -> None:
    """Vestir de 4xx um `CHECK` violado esconderia um defeito do adapter."""
    erro = IntegrityError("", {}, _ErroDoDriver(constraint))
    assert _translate(erro, _PRODUTO) is erro


@pytest.mark.parametrize("constraint", ["fk_menu_items_product", "fk_sold_out_products_product"])
def test_a_fk_do_produto_no_cardapio_vira_produto_nao_encontrado(constraint: str) -> None:
    erro = IntegrityError("", {}, _ErroDoDriver(constraint))
    traduzido = menu_repository._translate(erro, ProductId("p1"))
    assert type(traduzido) is ProductNotFoundError
    assert "'p1'" in str(traduzido)


@pytest.mark.parametrize("constraint", ["ck_menu_items_price_not_negative", None])
def test_as_demais_do_cardapio_sobem_intactas(constraint: str | None) -> None:
    erro = IntegrityError("", {}, _ErroDoDriver(constraint))
    assert menu_repository._translate(erro, ProductId("p1")) is erro
