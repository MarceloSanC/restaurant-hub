"""A importação dos produtos do PDV: a prévia não grava, e a confirmação não sobrescreve."""

import pytest

from restaurant_hub.features.catalog.application.dtos.commands import (
    ImportPosProductsCommand,
    NewPosProduct,
    PosProductLink,
)
from restaurant_hub.features.catalog.application.dtos.queries import PreviewPosImportQuery
from restaurant_hub.features.catalog.application.dtos.results import (
    PosImportItemResult,
    PosImportResult,
    ProductResult,
)
from restaurant_hub.features.catalog.application.errors import InvalidPosImportError
from restaurant_hub.features.catalog.application.ports.out.pos_product_reader import PosProduct
from restaurant_hub.features.catalog.application.use_cases.import_pos_products import (
    MAX_IMPORT_ITEMS,
)
from restaurant_hub.features.catalog.domain.entities.product import MAX_PRODUCT_NAME_LENGTH, Product
from restaurant_hub.features.catalog.domain.exceptions.errors import InvalidProductNameError
from restaurant_hub.features.catalog.domain.value_objects.identifiers import ProductId
from tests.unit.features.catalog.application.support import T1, T2, World, edit_of

pytestmark = pytest.mark.unit


def _preview(world: World, *products: PosProduct) -> tuple[PosImportItemResult, ...]:
    world.pos.products[T1] = products
    return world.preview_import.execute(PreviewPosImportQuery(world.owner, T1))


def _import(
    world: World, *create: NewPosProduct, link: tuple[tuple[str, str], ...] = ()
) -> PosImportResult:
    return world.import_products.execute(
        ImportPosProductsCommand(
            world.owner,
            T1,
            create=create,
            link=tuple(PosProductLink(code, ProductId(target)) for code, target in link),
        )
    )


def _stored(world: World) -> list[Product]:
    return list(world.products.list_by_tenant(T1, include_inactive=True, limit=None, offset=0))


def _skips(result: PosImportResult) -> list[tuple[str, str, ProductResult | None]]:
    return [(item.pos_code, item.reason, item.product) for item in result.skipped]


# ---------------------------------------------------------------------------
# Prévia
# ---------------------------------------------------------------------------


def test_a_previa_compara_pelo_codigo_na_ordem_do_pdv_e_nao_grava() -> None:
    world = World()
    linked = world.created("Nome da casa", group="Pratos", pos_code="1")
    world.created("Do vizinho", pos_code="2", by=world.other_owner)
    before = [(p.id, p.version) for p in _stored(world)]

    items = _preview(
        world, PosProduct("2", "Zebra", active=False), PosProduct("1", "MOQUECA", active=True)
    )

    assert [(i.pos_code, i.name, i.active, i.status, i.product) for i in items] == [
        ("2", "Zebra", False, "new", None),
        ("1", "MOQUECA", True, "linked", linked),
    ]
    assert [(p.id, p.version) for p in _stored(world)] == before
    assert "import_products" not in world.products.calls


def test_a_previa_acha_o_dono_desativado_do_codigo() -> None:
    world = World()
    created = world.created("Antigo", pos_code="1")
    world.update.execute(edit_of(world, created, active=False))
    [item] = _preview(world, PosProduct("1", "Antigo", active=True))
    assert item.status == "linked"
    assert item.product is not None
    assert not item.product.active


def test_o_mesmo_nome_so_sugere_quem_ainda_nao_tem_codigo() -> None:
    world = World()
    candidate = world.created("Suco  de Uva")
    world.created("suco de uva", pos_code="7")
    world.created("Suco")
    [item] = _preview(world, PosProduct("1", " SUCO DE UVA ", active=True))
    assert item.same_name == (candidate,)
    assert item.status == "new"


@pytest.mark.parametrize(
    ("product", "word"),
    [
        (PosProduct("x" * 61, "Café", active=True), "código"),
        (PosProduct("1", "x" * (MAX_PRODUCT_NAME_LENGTH + 1), active=True), "nome"),
    ],
)
def test_o_que_o_dominio_recusaria_vem_marcado(product: PosProduct, word: str) -> None:
    [item] = _preview(World(), product)
    assert item.status == "invalid"
    assert item.problem is not None
    assert word in item.problem


def test_o_nome_ruim_no_pdv_nao_estraga_o_que_ja_esta_ligado() -> None:
    world = World()
    world.created("Bom nome", pos_code="1")
    [item] = _preview(world, PosProduct("1", "x" * 500, active=True))
    assert (item.status, item.problem) == ("linked", None)


# ---------------------------------------------------------------------------
# Confirmação
# ---------------------------------------------------------------------------


def test_cadastra_os_novos_e_liga_os_que_existem_sem_mudar_nome_nem_grupo() -> None:
    world = World()
    mine = world.created("Moqueca da casa", group="Pratos")

    result = _import(world, NewPosProduct("2", "Café", "Bebidas"), link=(("1", mine.id),))

    [created] = result.created
    assert (created.name, created.group, created.pos_code, created.active, created.version) == (
        "Café",
        "Bebidas",
        "2",
        True,
        1,
    )
    [linked] = result.linked
    assert (linked.id, linked.name, linked.group, linked.pos_code, linked.version) == (
        mine.id,
        "Moqueca da casa",
        "Pratos",
        "1",
        2,
    )
    assert result.skipped == ()


def test_ligar_um_desativado_nao_o_reativa() -> None:
    world = World()
    created = world.created("Antigo")
    world.update.execute(edit_of(world, created, active=False))
    [linked] = _import(world, link=(("1", created.id),)).linked
    assert not linked.active


def test_repetir_o_pedido_nao_duplica_e_diz_por_que() -> None:
    world = World()
    mine = world.created("Moqueca")
    request = (NewPosProduct("2", "Café"),)
    first = _import(world, *request, link=(("1", mine.id),))
    second = _import(world, *request, link=(("1", mine.id),))

    assert (second.created, second.linked) == ((), ())
    assert _skips(second) == [
        ("2", "code_taken", first.created[0]),
        ("1", "already_linked", first.linked[0]),
    ]
    assert len(_stored(world)) == 2  # noqa: PLR2004 — o ligado e o novo


def test_codigo_de_outro_produto_e_apontado_e_nao_trocado_e_o_resto_entra() -> None:
    world = World()
    owner = world.created("Dono do código", pos_code="1")
    mine = world.created("Moqueca")
    other = world.created("Com outro código", pos_code="5")
    foreign = world.created("Do vizinho", by=world.other_owner)

    result = _import(
        world,
        NewPosProduct("4", "Entra"),
        link=(("1", mine.id), ("6", other.id), ("7", foreign.id), ("8", "nao-existe")),
    )

    assert _skips(result) == [
        ("1", "code_taken", owner),
        ("6", "product_has_code", other),
        ("7", "product_not_found", None),
        ("8", "product_not_found", None),
    ]
    assert [p.pos_code for p in result.created] == ["4"]
    codes = {p.name: p.pos_code.value if p.pos_code else None for p in _stored(world)}
    assert codes == {
        "Dono do código": "1",
        "Moqueca": None,
        "Com outro código": "5",
        "Entra": "4",
    }
    [neighbour] = world.products.list_by_tenant(T2, include_inactive=True, limit=None, offset=0)
    assert neighbour.pos_code is None


def test_quem_editou_no_meio_vence_e_o_item_volta_como_mudou(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = World()
    mine = world.created("Moqueca")
    write = world.products.import_products

    def edited_just_before(*args: object) -> object:
        world.update.execute(edit_of(world, mine))
        return write(*args)  # type: ignore[arg-type]

    monkeypatch.setattr(world.products, "import_products", edited_just_before)
    result = _import(world, link=(("1", mine.id),))

    assert [(code, reason) for code, reason, _ in _skips(result)] == [("1", "changed")]
    [stored] = _stored(world)
    assert (stored.pos_code, stored.version) == (None, 2)


@pytest.mark.parametrize(
    ("create", "link"),
    [
        ((), ()),
        ((NewPosProduct("1", "a"), NewPosProduct("1", "b")), ()),
        ((NewPosProduct("1", "a"),), (("1", "p"),)),
        ((), (("1", "p"), ("2", "p"))),
        (tuple(NewPosProduct(str(n), "a") for n in range(MAX_IMPORT_ITEMS + 1)), ()),
    ],
    ids=["vazio", "codigo-repetido", "codigo-nos-dois", "produto-repetido", "grande-demais"],
)
def test_pedido_mal_formado_e_recusado_inteiro(
    create: tuple[NewPosProduct, ...], link: tuple[tuple[str, str], ...]
) -> None:
    world = World()
    with pytest.raises(InvalidPosImportError):
        _import(world, *create, link=link)
    assert world.products.calls == []


def test_o_teto_exato_passa() -> None:
    world = World()
    result = _import(world, *(NewPosProduct(str(n), "a") for n in range(MAX_IMPORT_ITEMS)))
    assert len(result.created) == MAX_IMPORT_ITEMS


def test_um_nome_invalido_nao_grava_nenhum() -> None:
    world = World()
    with pytest.raises(InvalidProductNameError):
        _import(world, NewPosProduct("1", "Bom"), NewPosProduct("2", " "))
    assert _stored(world) == []
