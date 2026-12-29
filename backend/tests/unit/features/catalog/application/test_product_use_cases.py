"""Os use cases do cadastro e as leituras de produto da fachada, sobre os fakes."""

import dataclasses

import pytest

from restaurant_hub.features.catalog.application.dtos.queries import ListProductsQuery
from restaurant_hub.features.catalog.application.dtos.results import ProductResult
from restaurant_hub.features.catalog.application.errors import (
    PosCodeAlreadyUsedError,
    ProductNotFoundError,
    ProductVersionConflictError,
)
from restaurant_hub.features.catalog.application.facade import CatalogProduct, CatalogReadFacade
from restaurant_hub.features.catalog.domain.entities.product import Product
from restaurant_hub.features.catalog.domain.exceptions.errors import (
    InvalidPosCodeError,
    InvalidProductNameError,
)
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId, TenantId
from tests.fakes.features.catalog.in_memory_product_repository import InMemoryProductRepository
from tests.unit.features.catalog.application.support import T1, T2, World, edit_of

pytestmark = pytest.mark.unit


def test_cadastrar_grava_e_devolve_o_produto_ativo_na_versao_1() -> None:
    world = World()
    criado = world.created("Moqueca", group="Pratos", pos_code="001")

    assert criado == ProductResult(
        id="00000000-0000-0000-0000-000000000001",
        name="Moqueca",
        group="Pratos",
        pos_code="001",
        active=True,
        version=1,
    )
    assert world.names() == ["Moqueca"]


@pytest.mark.parametrize(
    ("nome", "codigo", "erro"),
    [(" ", None, InvalidProductNameError), ("Moqueca", " 1", InvalidPosCodeError)],
)
def test_cadastro_invalido_nao_grava(nome: str, codigo: str | None, erro: type[Exception]) -> None:
    world = World()
    with pytest.raises(erro):
        world.created(nome, pos_code=codigo)
    assert "add" not in world.products.calls


def test_codigo_ja_usado_no_restaurante_e_recusado_e_no_outro_nao() -> None:
    world = World()
    world.created("Moqueca", pos_code="001")
    with pytest.raises(PosCodeAlreadyUsedError):
        world.created("Peixada", pos_code="001")
    world.created("Peixada", pos_code="001", by=world.other_owner)
    assert world.names() == ["Moqueca"]


def test_codigo_de_produto_desativado_continua_ocupado() -> None:
    world = World()
    world.update.execute(edit_of(world, world.created("Moqueca", pos_code="001"), active=False))
    with pytest.raises(PosCodeAlreadyUsedError):
        world.created("Peixada", pos_code="001")


def test_nome_repetido_e_aceito() -> None:
    world = World()
    world.created("Moqueca")
    world.created("Moqueca")
    assert world.names() == ["Moqueca", "Moqueca"]


def test_editar_substitui_o_cadastro_e_devolve_a_versao_nova() -> None:
    world = World()
    criado = world.created("Moqueca", group="Pratos", pos_code="001")
    comando = dataclasses.replace(
        edit_of(world, criado), name="Moqueca G", group=None, pos_code=None, active=False
    )

    editado = world.update.execute(comando)

    assert editado == ProductResult(criado.id, "Moqueca G", None, None, False, 2)
    gravado = world.products.find_by_id(T1, ProductId(criado.id))
    assert gravado is not None
    assert (gravado.name, gravado.active, gravado.version) == ("Moqueca G", False, 2)


def test_desativar_tira_da_lista_e_reativar_devolve() -> None:
    world = World()
    inativo = world.update.execute(edit_of(world, world.created("Moqueca"), active=False))
    assert world.names() == []
    assert world.names(include_inactive=True) == ["Moqueca"]
    world.update.execute(edit_of(world, inativo, active=True))
    assert world.names() == ["Moqueca"]


@pytest.mark.parametrize("vista", [1, 3])
def test_versao_diferente_da_gravada_e_recusada_sem_gravar(vista: int) -> None:
    world = World()
    criado = world.created("Moqueca")
    world.update.execute(edit_of(world, criado, pos_code="001"))

    with pytest.raises(ProductVersionConflictError) as excinfo:
        world.update.execute(edit_of(world, criado, pos_code="002", expected_version=vista))

    assert (excinfo.value.expected_version, excinfo.value.current_version) == (vista, 2)
    assert world.products.calls.count("update") == 1


def test_edicao_que_entra_entre_a_leitura_e_a_gravacao_e_recusada() -> None:
    """A versão confere na leitura, e outra edição comita antes da gravação."""

    class ComOutraEdicaoNoMeio(InMemoryProductRepository):
        def find_by_id(self, tenant_id: TenantId, product_id: ProductId) -> Product | None:
            lido = super().find_by_id(tenant_id, product_id)
            if lido is not None and lido.version == 1:
                super().update(lido.edit(name="Do outro", group=None, pos_code=None, active=True))
            return lido

    world = World(products=ComOutraEdicaoNoMeio())
    criado = world.created("Moqueca")

    with pytest.raises(ProductVersionConflictError):
        world.update.execute(edit_of(world, criado, pos_code="001"))

    assert world.names() == ["Do outro"]


def test_produto_de_outro_restaurante_e_o_mesmo_erro_do_inexistente() -> None:
    world = World()
    alheio = world.created("Do outro", by=world.other_owner)
    comando = edit_of(world, alheio)
    with pytest.raises(ProductNotFoundError) as do_alheio:
        world.update.execute(comando)
    with pytest.raises(ProductNotFoundError) as do_inexistente:
        world.update.execute(dataclasses.replace(comando, product_id=ProductId("nao-existe")))

    assert str(do_alheio.value).replace(alheio.id, "X") == str(do_inexistente.value).replace(
        "nao-existe", "X"
    )
    gravado = world.products.find_by_id(T2, ProductId(alheio.id))
    assert gravado is not None
    assert gravado.version == 1


@pytest.mark.parametrize(
    ("limit", "offset", "nomes", "ha_mais"),
    [
        (2, 0, ["A", "B"], True),
        (2, 1, ["B", "C"], False),
        (3, 0, ["A", "B", "C"], False),
        (2, 3, [], False),
    ],
)
def test_a_pagina_traz_ate_o_limite_e_diz_se_ha_mais(
    limit: int, offset: int, nomes: list[str], ha_mais: bool
) -> None:
    world = World()
    for nome in ("C", "A", "B"):
        world.created(nome)
    pagina = world.list.execute(ListProductsQuery(world.owner, T1, limit=limit, offset=offset))
    assert [p.name for p in pagina.products] == nomes
    assert pagina.has_more is ha_mais


# ---------------------------------------------------------------------------
# A fachada de leitura (ADR 0.0.0034)
# ---------------------------------------------------------------------------


def _fachada() -> tuple[CatalogReadFacade, ProductResult, ProductResult]:
    """t1 com um ativo (001) e um desativado (002); t2 com o mesmo código 001."""
    world = World()
    ativo = world.created("Moqueca", pos_code="001")
    inativo = world.update.execute(
        edit_of(world, world.created("Peixada", pos_code="002"), active=False)
    )
    world.created("Do outro", pos_code="001", by=world.other_owner)
    return CatalogReadFacade(world.products, world.menu), ativo, inativo


def test_a_fachada_le_por_id_so_do_restaurante_com_os_desativados() -> None:
    fachada, ativo, inativo = _fachada()
    pedidos = frozenset({ativo.id, inativo.id, "nao-existe"})
    assert fachada.list_products("t1", pedidos) == (
        CatalogProduct(ativo.id, "Moqueca", active=True, pos_code="001"),
        CatalogProduct(inativo.id, "Peixada", active=False, pos_code="002"),
    )
    assert fachada.list_products("t2", pedidos) == ()


def test_a_fachada_casa_a_venda_pelo_codigo_exato() -> None:
    """Código estranho num arquivo de venda (vazio, longo, com espaço) não derruba a leitura."""
    fachada, ativo, inativo = _fachada()
    codigos = frozenset({"001", "002", "1", "", " 001", "x" * 500, "999"})
    achados = fachada.list_products_by_pos_codes("t1", codigos)
    assert [p.product_id for p in achados] == [ativo.id, inativo.id]
    assert [p.name for p in fachada.list_products_by_pos_codes("t2", codigos)] == ["Do outro"]
    assert fachada.list_products_by_pos_codes("t1", frozenset()) == ()


def test_a_fachada_lista_todos_os_ativos_do_restaurante() -> None:
    fachada, ativo, _ = _fachada()
    assert [p.product_id for p in fachada.list_active_products("t1")] == [ativo.id]
    assert [p.name for p in fachada.list_active_products("t2")] == ["Do outro"]
