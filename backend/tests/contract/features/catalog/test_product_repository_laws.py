"""As leis L-PR1…L-PR6 do `ProductRepository`, contra o fake e contra o Postgres."""

import pytest

from restaurant_hub.features.catalog.adapters.out.postgres.product_repository import (
    PostgresProductRepository,
)
from restaurant_hub.features.catalog.application.errors import (
    PosCodeAlreadyUsedError,
    ProductAlreadyExistsError,
    ProductNotFoundError,
    ProductVersionConflictError,
)
from restaurant_hub.features.catalog.application.ports.out.product_repository import (
    ProductRepository,
)
from restaurant_hub.features.catalog.domain.entities.product import Product
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId, TenantId
from restaurant_hub.features.catalog.domain.value_objects.pos_code import PosCode
from tests.contract.features.catalog.conftest import PRODUCT_IMPLEMENTATIONS
from tests.fakes.features.catalog.in_memory_product_repository import InMemoryProductRepository

pytestmark = pytest.mark.contract

T1, T2 = TenantId("t1"), TenantId("t2")


def _produto(
    id: str, name: str = "Moqueca", *, tenant: TenantId = T1, codigo: str | None = None
) -> Product:
    return Product(
        id=ProductId(id),
        tenant_id=tenant,
        name=name,
        pos_code=PosCode(codigo) if codigo is not None else None,
    )


def _campos(produto: Product | None) -> tuple[object, ...]:
    """Todos os campos: a igualdade da entidade é só pelo id."""
    assert produto is not None
    return (
        produto.id,
        produto.tenant_id,
        produto.name,
        produto.group,
        produto.pos_code,
        produto.active,
        produto.version,
    )


def _editado(produto: Product, name: str = "Editado", codigo: str | None = None) -> Product:
    return produto.edit(
        name=name, group=None, pos_code=PosCode(codigo) if codigo else None, active=True
    )


def test_a_fixture_roda_as_duas_implementacoes() -> None:
    assert PRODUCT_IMPLEMENTATIONS == ("fake", "postgres")


def test_a_fixture_nao_troca_uma_pela_outra(
    produtos: ProductRepository, request: pytest.FixtureRequest
) -> None:
    esperado = {"fake": InMemoryProductRepository, "postgres": PostgresProductRepository}
    parametro = next(p for p in PRODUCT_IMPLEMENTATIONS if f"[{p}]" in request.node.name)
    assert type(produtos) is esperado[parametro]


@pytest.mark.parametrize(
    "produto",
    [
        Product(ProductId("p1"), T1, "Moqueca"),
        Product(
            ProductId("p1"),
            T1,
            "  Açaí\n🍧 ",
            "Bebidas ",
            PosCode("A 1'%"),
            active=False,
            version=7,
        ),
    ],
    ids=["minimo", "completo-verbatim"],
)
def test_ida_e_volta_preserva_todos_os_campos(
    produtos: ProductRepository, produto: Product
) -> None:
    produtos.add(produto)
    assert _campos(produtos.find_by_id(T1, produto.id)) == _campos(produto)


# --- L-PR1 -----------------------------------------------------------------


@pytest.mark.parametrize("tenant", [T1, T2], ids=["mesmo-tenant", "outro-tenant"])
def test_l_pr1_add_com_id_usado_e_recusado_sem_sobrescrever(
    produtos: ProductRepository, tenant: TenantId
) -> None:
    produtos.add(_produto("p1", "Primeiro"))
    with pytest.raises(ProductAlreadyExistsError):
        produtos.add(_produto("p1", "Segundo", tenant=tenant))
    achado = produtos.find_by_id(T1, ProductId("p1"))
    assert achado is not None
    assert achado.name == "Primeiro"


# --- L-PR2 -----------------------------------------------------------------


def test_l_pr2_nenhuma_leitura_cruza_restaurante(produtos: ProductRepository) -> None:
    alheio = _produto("p1", codigo="001")
    produtos.add(alheio)
    assert produtos.find_by_id(T2, alheio.id) is None
    assert produtos.list_by_tenant(T2, include_inactive=True, limit=10, offset=0) == ()
    assert produtos.list_by_ids(T2, frozenset({alheio.id})) == ()
    assert produtos.list_by_pos_codes(T2, frozenset({PosCode("001")})) == ()


def test_l_pr2_update_de_outro_restaurante_e_o_inexistente(produtos: ProductRepository) -> None:
    alheio = _produto("p1")
    produtos.add(alheio)
    with pytest.raises(ProductNotFoundError):
        produtos.update(_editado(_produto("p1", tenant=T2)))
    with pytest.raises(ProductNotFoundError):
        produtos.update(_editado(_produto("p2")))
    assert _campos(produtos.find_by_id(T1, alheio.id)) == _campos(alheio)


# --- L-PR3 -----------------------------------------------------------------


def test_l_pr3_codigo_unico_no_restaurante_e_livre_no_outro(produtos: ProductRepository) -> None:
    produtos.add(_produto("p1", codigo="001"))
    with pytest.raises(PosCodeAlreadyUsedError, match="'001'"):
        produtos.add(_produto("p2", codigo="001"))
    assert produtos.find_by_id(T1, ProductId("p2")) is None
    produtos.add(_produto("p3", tenant=T2, codigo="001"))


def test_l_pr3_inativo_ocupa_o_codigo(produtos: ProductRepository) -> None:
    produtos.add(Product(ProductId("p1"), T1, "Moqueca", pos_code=PosCode("001"), active=False))
    with pytest.raises(PosCodeAlreadyUsedError):
        produtos.add(_produto("p2", codigo="001"))


def test_l_pr3_update_para_codigo_alheio_e_recusado_e_o_proprio_e_mantido(
    produtos: ProductRepository,
) -> None:
    produtos.add(_produto("p1", codigo="001"))
    segundo = _produto("p2", codigo="002")
    produtos.add(segundo)
    with pytest.raises(PosCodeAlreadyUsedError):
        produtos.update(_editado(segundo, codigo="001"))
    assert _campos(produtos.find_by_id(T1, segundo.id)) == _campos(segundo)
    produtos.update(_editado(segundo, codigo="002"))


def test_l_pr3_sem_codigo_nao_conflita_e_a_comparacao_e_exata(
    produtos: ProductRepository,
) -> None:
    codigos = [None, None, "1", "01", "a", "A"]
    for i, codigo in enumerate(codigos):
        produtos.add(_produto(f"p{i}", codigo=codigo))
    achados = produtos.list_by_pos_codes(T1, frozenset({PosCode("01"), PosCode("A")}))
    assert {p.id for p in achados} == {"p3", "p5"}
    assert produtos.list_by_pos_codes(T1, frozenset()) == ()


def test_l_pr3_codigo_liberado_pode_ser_usado(produtos: ProductRepository) -> None:
    primeiro = _produto("p1", codigo="001")
    produtos.add(primeiro)
    produtos.update(_editado(primeiro))
    produtos.add(_produto("p2", codigo="001"))


# --- L-PR4 -----------------------------------------------------------------


def test_l_pr4_update_grava_todos_os_campos_sobre_a_versao_anterior(
    produtos: ProductRepository,
) -> None:
    original = Product(ProductId("p1"), T1, "Moqueca", "Pratos", PosCode("001"))
    produtos.add(original)
    editado = original.edit(name="Outro", group="G", pos_code=PosCode("2"), active=False)
    produtos.update(editado)
    assert _campos(produtos.find_by_id(T1, original.id)) == _campos(editado)


def test_l_pr4_versao_que_nao_e_a_anterior_e_recusada_e_nada_muda(
    produtos: ProductRepository,
) -> None:
    original = _produto("p1")
    produtos.add(original)
    segunda = _editado(original, "Segunda")
    produtos.update(segunda)

    with pytest.raises(ProductVersionConflictError) as velha:
        produtos.update(_editado(original, "Velha"))
    with pytest.raises(ProductVersionConflictError) as adiantada:
        produtos.update(_editado(_editado(segunda), "Adiantada"))

    assert (velha.value.expected_version, velha.value.current_version) == (1, 2)
    assert (adiantada.value.expected_version, adiantada.value.current_version) == (3, 2)
    assert _campos(produtos.find_by_id(T1, original.id)) == _campos(segunda)


# --- L-PR5 -----------------------------------------------------------------


def test_l_pr5_a_ordem_e_por_ponto_de_codigo_com_desempate_por_id(
    produtos: ProductRepository,
) -> None:
    for id, nome in [("p3", "Água"), ("p2", "b"), ("p5", "B"), ("p1", "b"), ("p4", "a b")]:
        produtos.add(_produto(id, nome, codigo=id))
    ordem = ["p5", "p4", "p1", "p2", "p3"]
    pagina = produtos.list_by_tenant(T1, include_inactive=True, limit=10, offset=0)
    assert [p.id for p in pagina] == ordem
    ids = frozenset(ProductId(id) for id in ordem)
    assert [p.id for p in produtos.list_by_ids(T1, ids)] == ordem
    codigos = frozenset(PosCode(id) for id in ordem)
    assert [p.id for p in produtos.list_by_pos_codes(T1, codigos)] == ordem


def test_a_pagina_conta_so_o_que_o_filtro_deixa(produtos: ProductRepository) -> None:
    for i in range(5):
        produtos.add(Product(ProductId(f"p{i}"), T1, f"N{i}", active=i != 1))
    ativos = produtos.list_by_tenant(T1, include_inactive=False, limit=2, offset=1)
    todos = produtos.list_by_tenant(T1, include_inactive=True, limit=2, offset=1)
    assert [p.id for p in ativos] == ["p2", "p3"]
    assert [p.id for p in todos] == ["p1", "p2"]
    sem_teto = produtos.list_by_tenant(T1, include_inactive=False, limit=None, offset=0)
    assert [p.id for p in sem_teto] == ["p0", "p2", "p3", "p4"]


def test_as_listas_por_chave_trazem_inativo_e_omitem_o_desconhecido(
    produtos: ProductRepository,
) -> None:
    produtos.add(Product(ProductId("p1"), T1, "Moqueca", pos_code=PosCode("001"), active=False))
    por_id = produtos.list_by_ids(T1, frozenset({ProductId("p1"), ProductId("nada")}))
    por_codigo = produtos.list_by_pos_codes(T1, frozenset({PosCode("001"), PosCode("9")}))
    assert [p.id for p in por_id] == [p.id for p in por_codigo] == ["p1"]
    assert produtos.list_by_ids(T1, frozenset()) == ()


def test_l_pr6_grava_novos_e_ligados_e_so_troca_o_codigo(produtos: ProductRepository) -> None:
    gravado = Product(ProductId("p1"), T1, "Moqueca", "Pratos", None, active=False, version=3)
    produtos.add(gravado)
    novo = _produto("p2", "Café", codigo="2")
    ligado = gravado.edit(name="Outro", group=None, pos_code=PosCode("1"), active=True)

    assert produtos.import_products(T1, [novo], [ligado]) == {"p1", "p2"}

    assert _campos(produtos.find_by_id(T1, ProductId("p2"))) == _campos(novo)
    esperado = Product(ProductId("p1"), T1, "Moqueca", "Pratos", PosCode("1"), False, 4)
    assert _campos(produtos.find_by_id(T1, ProductId("p1"))) == _campos(esperado)


def test_l_pr6_o_que_nao_cabe_fica_de_fora_e_o_resto_entra(produtos: ProductRepository) -> None:
    dono = _produto("dono", codigo="1")
    livre = _produto("livre")
    velho = _produto("velho")
    alheio = _produto("alheio", tenant=T2)
    ultimo = _produto("ultimo")
    for produto in (dono, livre, velho, alheio, ultimo):
        produtos.add(produto)
    produtos.update(_editado(velho))

    escritos = produtos.import_products(
        T1,
        [
            _produto("novo-1", codigo="1"),
            _produto("novo-2", codigo="2"),
            _produto("livre", "Id já usado", codigo="9"),
        ],
        [
            _editado(livre, codigo="1"),
            _editado(velho, codigo="3"),
            _editado(alheio, codigo="4"),
            _editado(_produto("nao-existe"), codigo="5"),
            _editado(ultimo, codigo="6"),
        ],
    )

    assert escritos == {"novo-2", "ultimo"}
    assert _campos(produtos.find_by_id(T1, livre.id)) == _campos(livre)
    assert _campos(produtos.find_by_id(T2, alheio.id)) == _campos(alheio)
    assert _campos(produtos.find_by_id(T1, dono.id)) == _campos(dono)
    todos = produtos.list_by_tenant(T1, include_inactive=True, limit=None, offset=0)
    assert {p.id: p.pos_code.value if p.pos_code else None for p in todos} == {
        "dono": "1",
        "livre": None,
        "velho": None,
        "ultimo": "6",
        "novo-2": "2",
    }


def test_l_pr6_sem_nada_a_gravar(produtos: ProductRepository) -> None:
    assert produtos.import_products(T1, [], []) == frozenset()
