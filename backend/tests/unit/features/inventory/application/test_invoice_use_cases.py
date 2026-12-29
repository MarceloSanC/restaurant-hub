"""Os use cases da nota de compra sobre os fakes: prévia, ligação, entrada e estorno."""

from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest

from restaurant_hub.features.inventory.application.dtos.commands import (
    CreateIngredientCommand,
    RecordCountCommand,
    ReverseEntryCommand,
)
from restaurant_hub.features.inventory.application.dtos.invoice_commands import (
    LinkSupplierItemCommand,
    ReceiveInvoiceCommand,
    ReverseInvoiceCommand,
    SetNotStockCommand,
)
from restaurant_hub.features.inventory.application.dtos.invoice_queries import (
    ListInvoicesQuery,
    PreviewInvoiceQuery,
)
from restaurant_hub.features.inventory.application.dtos.invoice_results import (
    InvoicePreviewResult,
    NotStockItemResult,
    NotStockResult,
    ReceivedInvoiceResult,
    SupplierItemLinkResult,
)
from restaurant_hub.features.inventory.application.dtos.queries import ListStockEntriesQuery
from restaurant_hub.features.inventory.application.dtos.results import IngredientResult
from restaurant_hub.features.inventory.application.errors import (
    IngredientNotFoundError,
    InvalidStockRequestError,
    InvoiceAlreadyReceivedError,
    InvoiceItemsPendingError,
    InvoiceNotFoundError,
    UnreadableInvoiceError,
)
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STOCK,
)
from restaurant_hub.features.inventory.domain.exceptions.errors import (
    EntryBelongsToInvoiceError,
    InvalidConversionFactorError,
    InvalidInvoiceError,
    InvoiceAlreadyReversedError,
    InvoicePrecedesCountError,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import IngredientId, UnitId
from restaurant_hub.features.inventory.domain.value_objects.invoice_origin import InvoiceId
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress
from tests.fakes.features.inventory.nfe_builder import (
    OTHER_SUPPLIER,
    SUPPLIER,
    Line,
    access_key,
    nfe,
)
from tests.unit.features.inventory.application.support import I1, NOW, T1, U1, World

pytestmark = pytest.mark.unit

U2 = UnitId("u2")
FARINHA = Line("FAR-25", "FARINHA DE TRIGO SC 25KG", "SC", "3.0000", "210.00")
DUAS = nfe(Line(), FARINHA)


@pytest.fixture
def world() -> World:
    mundo = World()
    mundo.guard.grant(PERMISSION_MANAGE_STOCK, tenant_id=T1, unit_id=U2)
    return mundo


def _run(world: World, name: str, command: object) -> Any:  # noqa: ANN401 — um result por use case
    return world.use_cases()[name].execute(command)


def _link(  # noqa: PLR0913 — a ligação é o que os testes variam
    world: World,
    code: str = "TOM-01",
    unit: str = "CX",
    factor: str = "20",
    *,
    ingredient: IngredientId = I1,
    supplier: str = SUPPLIER,
    at: UnitId = U1,
) -> SupplierItemLinkResult:
    result: SupplierItemLinkResult = _run(
        world,
        "link_supplier_item",
        LinkSupplierItemCommand(
            world.actor, T1, at, supplier, code, unit, ingredient, Decimal(factor)
        ),
    )
    return result


def _mark(  # noqa: PLR0913 — a marca é o que os testes variam
    world: World,
    code: str = "FRETE",
    unit: str = "UN",
    *,
    supplier: str = SUPPLIER,
    at: UnitId = U1,
    not_stock: bool = True,
) -> NotStockResult:
    result: NotStockResult = _run(
        world,
        "set_not_stock",
        SetNotStockCommand(world.actor, T1, at, supplier, code, unit, not_stock),
    )
    return result


def _receive(world: World, xml: str, at: UnitId = U1) -> ReceivedInvoiceResult:
    result: ReceivedInvoiceResult = _run(
        world, "receive_invoice", ReceiveInvoiceCommand(world.actor, T1, at, xml.encode())
    )
    return result


def _preview(world: World, xml: str, at: UnitId = U1) -> InvoicePreviewResult:
    result: InvoicePreviewResult = _run(
        world, "preview_invoice", PreviewInvoiceQuery(world.actor, T1, at, xml.encode())
    )
    return result


def _reverse(world: World, invoice_id: str, at: UnitId = U1) -> ReceivedInvoiceResult:
    result: ReceivedInvoiceResult = _run(
        world,
        "reverse_invoice",
        ReverseInvoiceCommand(world.actor, T1, at, InvoiceId(invoice_id), "unidade errada"),
    )
    return result


def _balances(world: World, at: UnitId = U1) -> dict[str, Decimal]:
    return {str(id_): saldo for id_, saldo in world.entries.list_balances(T1, at).items()}


def _farinha(world: World) -> IngredientId:
    criado = _run(
        world,
        "create_ingredient",
        CreateIngredientCommand(world.actor, T1, U1, "Farinha", Measure.KILOGRAM),
    )
    return IngredientId(criado.ingredient_id)


def test_a_previa_mostra_o_ligado_e_o_pendente_e_nao_grava(world: World) -> None:
    _link(world)

    previa = _preview(world, DUAS)

    ligado, pendente = previa.items
    assert (previa.access_key, previa.series, previa.number) == (access_key(), 1, 1234)
    assert (previa.supplier_tax_id, previa.supplier_name) == (SUPPLIER, "Hortifruti Fictício Ltda")
    assert (previa.issued_at.isoformat(), previa.already_received) == (
        "2026-12-27T11:30:00+00:00",
        False,
    )
    assert (ligado.item_number, ligado.item_code, ligado.item_unit) == (1, "TOM-01", "CX")
    assert (ligado.description, ligado.total) == ("TOMATE ITALIANO CX 20KG", Decimal("180.00"))
    assert ligado.ingredient == IngredientResult(I1, "Tomate", Measure.KILOGRAM)
    assert (ligado.sold_quantity, ligado.factor, str(ligado.quantity)) == (
        Decimal(2),
        Decimal(20),
        "40.000",
    )
    assert (ligado.pending, pendente.pending, pendente.item_code) == (False, True, "FAR-25")
    assert (pendente.ingredient, pendente.factor, pendente.quantity) == (None, None, None)
    assert _balances(world) == {}
    assert world.invoices.list_by_unit(T1, U1, before=None, limit=9) == ()


def test_com_item_pendente_nada_entra_e_a_recusa_diz_quais(world: World) -> None:
    _link(world)

    with pytest.raises(InvoiceItemsPendingError, match=r": 2$"):
        _receive(world, DUAS)

    assert _balances(world) == {}
    assert not _preview(world, DUAS).already_received


def test_a_nota_ligada_entra_inteira_e_a_proxima_lembra_da_ligacao(world: World) -> None:
    farinha = _farinha(world)
    _link(world)
    gravada = _link(world, "FAR-25", "SC", "25", ingredient=farinha)

    recebida = _receive(world, DUAS)
    _receive(world, nfe(Line(quantity="0.5"), number=1235))

    assert gravada == SupplierItemLinkResult(
        SUPPLIER,
        "FAR-25",
        "SC",
        IngredientResult(farinha, "Farinha", Measure.KILOGRAM),
        Decimal(25),
    )
    assert _balances(world) == {I1: Decimal(50), farinha: Decimal(75)}
    assert (recebida.access_key, recebida.number, recebida.received_by) == (
        access_key(),
        1234,
        "ana",
    )
    assert (recebida.received_at, recebida.reversed_by, recebida.reversed_at) == (NOW, None, None)
    historico = _run(
        world, "list_stock_entries", ListStockEntriesQuery(world.actor, T1, U1, I1, None, 10)
    )
    assert [(e.kind, str(e.delta), e.recorded_by) for e in historico] == [
        ("invoice", "10.000", "ana"),
        ("invoice", "40.000", "ana"),
    ]
    assert historico[1].invoice_id == recebida.invoice_id


def test_a_mesma_nota_nao_entra_duas_vezes_nem_em_outra_unidade(world: World) -> None:
    _link(world)
    _receive(world, nfe())

    for unidade in (U1, U2):  # em U2 o item está pendente, e a recusa é a da nota repetida
        with pytest.raises(InvoiceAlreadyReceivedError):
            _receive(world, nfe(), at=unidade)
        assert _preview(world, nfe(), at=unidade).already_received
    assert (_balances(world), _balances(world, U2)) == ({I1: Decimal(40)}, {})


@pytest.mark.parametrize(
    ("outra", "factor"),
    [
        ({"unit": "UN"}, "1"),  # o mesmo código vendido de outro jeito
        ({"code": "tom-01"}, "1"),
        ({"supplier": OTHER_SUPPLIER}, "1"),
        ({"at": U2}, "1"),  # a ligação é da unidade
        ({}, "0.000001"),  # some ao arredondar para 3 casas
        ({}, "99999999"),
    ],
)
def test_ligacao_que_nao_serve_deixa_o_item_pendente(
    world: World, outra: dict[str, Any], factor: str
) -> None:
    if factor == "99999999":
        with pytest.raises(InvalidConversionFactorError):
            _link(world, factor=factor)
    else:
        _link(world, factor=factor, **outra)

    item = _preview(world, nfe()).items[0]

    assert item.pending
    assert (item.factor is None) == (bool(outra) or factor == "99999999")
    with pytest.raises(InvoiceItemsPendingError):
        _receive(world, nfe())


def test_ligar_de_novo_substitui_e_so_vale_dali_em_diante(world: World) -> None:
    _link(world, factor="10")
    _receive(world, nfe())
    _link(world, factor="20")
    _receive(world, nfe(number=2))

    assert _balances(world) == {I1: Decimal(60)}


def test_ligacao_invalida_nao_e_gravada(world: World) -> None:
    with pytest.raises(IngredientNotFoundError):
        _link(world, ingredient=IngredientId("nada"))
    with pytest.raises(InvalidInvoiceError):
        _link(world, supplier="11.222.333/0001-81")
    with pytest.raises(InvalidConversionFactorError):
        _link(world, factor="0")

    assert _preview(world, nfe()).items[0].pending


def test_a_nota_sai_inteira_por_estorno_e_pode_entrar_na_unidade_certa(world: World) -> None:
    _link(world)
    _link(world, at=U2)
    recebida = _receive(world, nfe())
    world.clock.advance(timedelta(hours=1))

    with pytest.raises(EntryBelongsToInvoiceError):
        _run(world, "reverse_entry", ReverseEntryCommand(world.actor, T1, U1, I1, 1))
    with pytest.raises(InvoiceNotFoundError):
        _reverse(world, recebida.invoice_id, at=U2)
    estornada = _reverse(world, recebida.invoice_id)
    with pytest.raises(InvoiceAlreadyReversedError):
        _reverse(world, recebida.invoice_id)
    outra = _receive(world, nfe(), at=U2)

    assert (estornada.reversed_by, estornada.reversed_at) == ("ana", NOW + timedelta(hours=1))
    assert outra.invoice_id != recebida.invoice_id
    assert (_balances(world), _balances(world, U2)) == ({I1: Decimal(0)}, {I1: Decimal(40)})
    ultimo = world.entries.list_entries(StockAddress(T1, U1, I1), before=None, limit=1)[0]
    assert ultimo.stamp.note == "unidade errada"


def test_contagem_depois_da_nota_impede_o_estorno(world: World) -> None:
    _link(world)
    recebida = _receive(world, nfe())
    _run(world, "record_count", RecordCountCommand(world.actor, T1, U1, I1, Decimal(39)))

    with pytest.raises(InvoicePrecedesCountError):
        _reverse(world, recebida.invoice_id)

    assert _balances(world) == {I1: Decimal(39)}
    assert _preview(world, nfe()).already_received


def test_a_lista_traz_as_estornadas_em_paginas(world: World) -> None:
    _link(world)
    ids = []
    for numero in (1, 2, 3):
        ids.append(_receive(world, nfe(number=numero)).invoice_id)
        world.clock.advance(timedelta(minutes=1))
    _reverse(world, ids[1])

    def pagina(before: str | None, limit: int) -> list[tuple[int, bool]]:
        cursor = None if before is None else InvoiceId(before)
        query = ListInvoicesQuery(world.actor, T1, U1, cursor, limit)
        return [
            (nota.number, nota.reversed_at is not None)
            for nota in _run(world, "list_invoices", query)
        ]

    assert pagina(None, 2) == [(3, False), (2, True)]
    assert pagina(ids[1], 2) == [(1, False)]
    for limit in (0, 201):
        with pytest.raises(InvalidStockRequestError):
            pagina(None, limit)


def test_a_lista_diz_o_nome_de_quem_recebeu_e_de_quem_estornou(world: World) -> None:
    _link(world)
    primeira = _receive(world, nfe(number=1))
    world.actor = world.guard.issue("bia", T1)
    _receive(world, nfe(number=2))
    estornada = _reverse(world, primeira.invoice_id)
    assert (estornada.received_by_name, estornada.reversed_by_name) == (None, None)
    world.authors.set_name(T1, "bia", "Bia")

    def nomes() -> list[tuple[str | None, str | None]]:
        lista = _run(world, "list_invoices", ListInvoicesQuery(world.actor, T1, U1, None, 10))
        return [
            (n.received_by_name, n.reversed_by_name)
            for n in sorted(lista, key=lambda n: int(n.number))
        ]

    assert nomes() == [(None, "Bia"), ("Bia", None)]
    world.authors.set_name(T1, "ana", "Ana")
    assert nomes() == [("Ana", "Bia"), ("Bia", None)]
    assert world.authors.asked == [frozenset({"ana", "bia"})] * 2


def test_arquivo_ilegivel_nao_chega_ao_estoque(world: World) -> None:
    for name, message in (
        ("receive_invoice", ReceiveInvoiceCommand(world.actor, T1, U1, b"nota")),
        ("preview_invoice", PreviewInvoiceQuery(world.actor, T1, U1, b"nota")),
    ):
        with pytest.raises(UnreadableInvoiceError):
            _run(world, name, message)


# Issue #445 — o item que não é estoque (ADR 9.4.0003).

FRETE = Line("FRETE", "FRETE ENTREGA", "UN", "1.0000", "35.00")
COM_FRETE = nfe(Line(), FRETE)


def test_o_item_marcado_entra_com_a_nota_sem_lancar_e_a_proxima_ja_o_traz(world: World) -> None:
    _link(world)
    marcada = _mark(world)

    antes = _preview(world, COM_FRETE).items[1]
    recebida = _receive(world, COM_FRETE)
    proxima = _preview(world, nfe(Line(), FRETE, number=2)).items

    assert marcada == NotStockResult(SUPPLIER, "FRETE", "UN", not_stock=True)
    assert (antes.not_stock, antes.pending) == (True, False)
    assert (antes.ingredient, antes.factor, antes.quantity) == (None, None, None)
    assert recebida.not_stock_items == (
        NotStockItemResult(2, "FRETE", "FRETE ENTREGA", "UN", Decimal(1), Decimal(35)),
    )
    assert _balances(world) == {I1: Decimal(40)}
    assert [(i.not_stock, i.pending) for i in proxima] == [(False, False), (True, False)]


def test_sem_ligacao_e_sem_marca_o_item_continua_pendente(world: World) -> None:
    """A marca de um item não cobre os outros, e a recusa diz só os que faltam."""
    _mark(world)
    tres = nfe(FRETE, Line(), FARINHA)

    assert [i.pending for i in _preview(world, tres).items] == [False, True, True]
    with pytest.raises(InvoiceItemsPendingError, match=r": 2, 3$"):
        _receive(world, tres)
    assert world.invoices.list_by_unit(T1, U1, before=None, limit=9) == ()


@pytest.mark.parametrize(
    "outra",
    [{"unit": "CX"}, {"code": "frete"}, {"supplier": OTHER_SUPPLIER}, {"at": U2}],
)
def test_a_marca_vale_so_para_o_mesmo_item_do_fornecedor_na_unidade(
    world: World, outra: dict[str, Any]
) -> None:
    _mark(world, **outra)

    item = _preview(world, nfe(FRETE)).items[0]

    assert (item.not_stock, item.pending) == (False, True)


def test_a_marca_e_a_ligacao_se_substituem(world: World) -> None:
    _mark(world, "TOM-01", "CX")
    _link(world)
    ligado = _preview(world, nfe()).items[0]
    _mark(world, "TOM-01", "CX")
    marcado = _preview(world, nfe()).items[0]

    assert (ligado.not_stock, ligado.pending, ligado.quantity) == (False, False, Decimal(40))
    assert (marcado.not_stock, marcado.pending, marcado.quantity) == (True, False, None)


def test_desfazer_a_marca_devolve_o_item_a_pendente_e_nao_apaga_ligacao(world: World) -> None:
    _mark(world)
    for _ in range(2):  # repetir não muda nada
        assert not _mark(world, not_stock=False).not_stock
    _link(world)
    _mark(world, "TOM-01", "CX", not_stock=False)

    tomate, frete = _preview(world, COM_FRETE).items

    assert (tomate.pending, tomate.factor) == (False, Decimal(20))
    assert (frete.not_stock, frete.pending) == (False, True)


def test_a_nota_so_com_itens_marcados_entra_sai_e_nao_toca_no_livro(world: World) -> None:
    _mark(world)
    recebida = _receive(world, nfe(FRETE))
    _mark(world, not_stock=False)  # mudar a marca depois não muda a nota guardada

    estornada = _reverse(world, recebida.invoice_id)
    _mark(world)
    _receive(world, nfe(FRETE))

    assert estornada.reversed_by == "ana"
    assert estornada.not_stock_items == recebida.not_stock_items != ()
    assert _balances(world) == {}


def test_marca_invalida_nao_e_gravada(world: World) -> None:
    errados: tuple[dict[str, Any], ...] = (
        {"supplier": "1"},
        {"code": " "},
        {"unit": "CAIXOTE"},
    )
    for errado in errados:
        with pytest.raises(InvalidInvoiceError):
            _mark(world, **errado)
