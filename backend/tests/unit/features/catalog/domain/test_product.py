"""A entidade `Product` e o value object `PosCode`: invariantes, limites e edição."""

import pytest

from restaurant_hub.features.catalog.domain.entities.product import (
    MAX_PRODUCT_GROUP_LENGTH,
    MAX_PRODUCT_NAME_LENGTH,
    Product,
)
from restaurant_hub.features.catalog.domain.exceptions.errors import (
    InvalidIdentifierError,
    InvalidPosCodeError,
    InvalidProductGroupError,
    InvalidProductNameError,
    InvalidProductVersionError,
)
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId, TenantId
from restaurant_hub.features.catalog.domain.value_objects.pos_code import (
    MAX_POS_CODE_LENGTH,
    PosCode,
)

pytestmark = pytest.mark.unit


def _produto(  # noqa: PLR0913 — um parâmetro por campo da entidade
    *,
    id: str = "p1",
    tenant_id: str = "t1",
    name: str = "Moqueca",
    group: str | None = None,
    pos_code: PosCode | None = None,
    active: bool = True,
    version: int = 1,
) -> Product:
    return Product(ProductId(id), TenantId(tenant_id), name, group, pos_code, active, version)


def test_nasce_ativo_na_versao_1_sem_grupo_nem_codigo() -> None:
    produto = Product(id=ProductId("p1"), tenant_id=TenantId("t1"), name="Moqueca")
    assert (produto.group, produto.pos_code, produto.active, produto.version) == (
        None,
        None,
        True,
        1,
    )


@pytest.mark.parametrize("nome", ["  Moqueca  ", "MOQUECA", "Açaí 500ml 🍧", "Pão\nde alho"])
def test_o_nome_e_guardado_como_veio(nome: str) -> None:
    assert _produto(name=nome).name == nome


@pytest.mark.parametrize("campo", ["id", "tenant_id"])
@pytest.mark.parametrize("valor", ["", "   "])
def test_identificador_vazio_e_recusado(campo: str, valor: str) -> None:
    with pytest.raises(InvalidIdentifierError):
        _produto(id=valor) if campo == "id" else _produto(tenant_id=valor)


@pytest.mark.parametrize(
    ("nome", "motivo"),
    [
        ("", "vazio"),
        (" \t", "vazio"),
        ("a\x00b", "NUL"),
        ("a\ud800", "texto válido"),
        ("\udfffa", "texto válido"),
        ("x" * (MAX_PRODUCT_NAME_LENGTH + 1), "limite de 120"),
    ],
)
def test_nome_invalido_diz_o_motivo(nome: str, motivo: str) -> None:
    with pytest.raises(InvalidProductNameError, match=motivo):
        _produto(name=nome)


@pytest.mark.parametrize(
    ("grupo", "motivo"),
    [
        ("", "vazio"),
        ("  ", "vazio"),
        ("a\x00b", "NUL"),
        ("x" * (MAX_PRODUCT_GROUP_LENGTH + 1), "limite de 60"),
    ],
)
def test_grupo_invalido_diz_o_motivo(grupo: str, motivo: str) -> None:
    with pytest.raises(InvalidProductGroupError, match=motivo):
        _produto(group=grupo)


@pytest.mark.parametrize(
    ("codigo", "motivo"),
    [
        ("", "vazio"),
        ("  ", "vazio"),
        ("a\x00b", "NUL"),
        ("x" * (MAX_POS_CODE_LENGTH + 1), "limite de 60"),
        (" 001", "espaço"),
        ("001 ", "espaço"),
        ("001\n", "espaço"),
    ],
)
def test_codigo_invalido_diz_o_motivo(codigo: str, motivo: str) -> None:
    with pytest.raises(InvalidPosCodeError, match=motivo):
        PosCode(codigo)


def test_os_limites_sao_inclusivos() -> None:
    produto = _produto(
        name="n" * MAX_PRODUCT_NAME_LENGTH,
        group="g" * MAX_PRODUCT_GROUP_LENGTH,
        pos_code=PosCode("c" * MAX_POS_CODE_LENGTH),
    )
    assert len(produto.name) == MAX_PRODUCT_NAME_LENGTH


def test_o_codigo_compara_por_igualdade_exata() -> None:
    assert PosCode("001") == PosCode("001")
    assert PosCode("001") != PosCode("1")
    assert PosCode("a1") != PosCode("A1")


@pytest.mark.parametrize("versao", [0, -1])
def test_versao_abaixo_de_1_e_recusada(versao: int) -> None:
    with pytest.raises(InvalidProductVersionError):
        _produto(version=versao)


def test_editar_substitui_o_cadastro_e_sobe_a_versao() -> None:
    antes = _produto(group="Pratos", pos_code=PosCode("001"), version=4)
    depois = antes.edit(name="Moqueca G", group=None, pos_code=PosCode("2"), active=False)

    assert (depois.id, depois.tenant_id) == ("p1", "t1")
    assert (depois.name, depois.group, depois.pos_code, depois.active, depois.version) == (
        "Moqueca G",
        None,
        PosCode("2"),
        False,
        5,
    )
    assert (antes.name, antes.active, antes.version) == ("Moqueca", True, 4)


def test_editar_revalida() -> None:
    with pytest.raises(InvalidProductNameError):
        _produto().edit(name=" ", group=None, pos_code=None, active=True)


def test_igualdade_e_por_identidade() -> None:
    assert _produto(name="A") == _produto(name="B")
    assert hash(_produto(name="A")) == hash(_produto(name="B"))
    assert _produto(id="p1") != _produto(id="p2")
    assert _produto() != "p1"
