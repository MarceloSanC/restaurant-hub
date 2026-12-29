"""Os use cases de insumo e de lançamento sobre os fakes; os da ficha têm o seu módulo."""

import dataclasses
from collections.abc import Callable
from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest

from restaurant_hub.features.inventory.application.dtos.commands import (
    CreateIngredientCommand,
    DeleteIngredientCommand,
    RecordCountCommand,
    RecordLossCommand,
    RecordReceiptCommand,
    RenameIngredientCommand,
    ReverseEntryCommand,
)
from restaurant_hub.features.inventory.application.dtos.queries import (
    ListStockEntriesQuery,
    ListStockQuery,
)
from restaurant_hub.features.inventory.application.dtos.results import (
    IngredientResult,
    StockEntryResult,
    StockItemResult,
)
from restaurant_hub.features.inventory.application.errors import (
    DuplicateIngredientNameError,
    EntryRequestReusedError,
    IngredientInUseError,
    IngredientNotFoundError,
    InvalidStockRequestError,
    StockEntryNotFoundError,
)
from restaurant_hub.features.inventory.domain.exceptions.errors import (
    EntryAlreadyReversedError,
    InvalidQuantityError,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import IngredientId
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure
from tests.unit.features.inventory.application.support import I1, NOW, T1, U1, World

pytestmark = pytest.mark.unit


@pytest.fixture
def world() -> World:
    return World()


def _run(world: World, name: str, command: object) -> Any:  # noqa: ANN401 — um result por use case
    return world.use_cases()[name].execute(command)


def _receive(world: World, quantity: str, ingredient: IngredientId = I1) -> StockEntryResult:
    result: StockEntryResult = _run(
        world,
        "record_receipt",
        RecordReceiptCommand(world.actor, T1, U1, ingredient, Decimal(quantity), "nota 12"),
    )
    return result


def _stock(world: World) -> list[tuple[str, str, bool]]:
    items: tuple[StockItemResult, ...] = _run(
        world, "list_stock", ListStockQuery(world.actor, T1, U1)
    )
    return [(i.ingredient.name, str(i.balance), i.negative) for i in items]


def test_cadastra_com_id_gerado_e_aparece_com_saldo_zero(world: World) -> None:
    criado = _run(
        world,
        "create_ingredient",
        CreateIngredientCommand(world.actor, T1, U1, "Leite", Measure.MILLILITER),
    )

    assert criado == IngredientResult(str(world.ids.generated[0]), "Leite", Measure.MILLILITER)
    assert _stock(world) == [("Leite", "0", False), ("Tomate", "0.000", False)]


def test_nome_repetido_e_recusado_ao_cadastrar_e_ao_renomear(world: World) -> None:
    comando = CreateIngredientCommand(world.actor, T1, U1, "Leite", Measure.LITER)
    _run(world, "create_ingredient", comando)

    with pytest.raises(DuplicateIngredientNameError):
        _run(world, "create_ingredient", comando)
    with pytest.raises(DuplicateIngredientNameError):
        _run(world, "rename_ingredient", RenameIngredientCommand(world.actor, T1, I1, "Leite"))


def test_renomeia_e_devolve_o_insumo(world: World) -> None:
    renomeado = _run(
        world, "rename_ingredient", RenameIngredientCommand(world.actor, T1, I1, "Tomate italiano")
    )

    assert renomeado == IngredientResult("i1", "Tomate italiano", Measure.KILOGRAM)
    assert _stock(world) == [("Tomate italiano", "0.000", False)]


def test_apaga_so_o_insumo_sem_lancamento(world: World) -> None:
    _receive(world, "1")
    comando = DeleteIngredientCommand(world.actor, T1, U1, I1)

    with pytest.raises(IngredientInUseError):
        _run(world, "delete_ingredient", comando)
    world.ingredients.ledger.clear()
    _run(world, "delete_ingredient", comando)

    assert _stock(world) == []


def test_o_lancamento_guarda_quem_quando_e_a_observacao(world: World) -> None:
    assert _receive(world, "12.5") == StockEntryResult(
        number=1,
        kind="receipt",
        delta=Decimal("12.500"),
        balance_after=Decimal("12.500"),
        negative=False,
        recorded_by="ana",
        recorded_at=NOW,
        note="nota 12",
        reverses=None,
        invoice_id=None,
        sales_day=None,
    )


def test_perda_contagem_e_estorno_movem_o_saldo(world: World) -> None:
    _receive(world, "10")
    world.clock.advance(timedelta(hours=1))
    perda = _run(
        world, "record_loss", RecordLossCommand(world.actor, T1, U1, I1, Decimal(12), None)
    )
    estorno = _run(world, "reverse_entry", ReverseEntryCommand(world.actor, T1, U1, I1, 2, "erro"))
    contagem = _run(
        world, "record_count", RecordCountCommand(world.actor, T1, U1, I1, Decimal("9.250"), "ok")
    )

    assert [
        (e.number, e.kind, str(e.delta), str(e.balance_after), e.negative, e.reverses, e.note)
        for e in (perda, estorno, contagem)
    ] == [
        (2, "loss", "-12.000", "-2.000", True, None, None),
        (3, "reversal", "12.000", "10.000", False, 2, "erro"),
        (4, "count", "-0.750", "9.250", False, None, "ok"),
    ]
    assert {e.recorded_at for e in (perda, estorno, contagem)} == {NOW + timedelta(hours=1)}
    assert _stock(world) == [("Tomate", "9.250", False)]
    with pytest.raises(EntryAlreadyReversedError):
        _run(world, "reverse_entry", ReverseEntryCommand(world.actor, T1, U1, I1, 2))
    with pytest.raises(StockEntryNotFoundError):
        _run(world, "reverse_entry", ReverseEntryCommand(world.actor, T1, U1, I1, 9))


def test_o_saldo_negativo_sai_com_o_aviso(world: World) -> None:
    _run(world, "record_loss", RecordLossCommand(world.actor, T1, U1, I1, Decimal(1)))

    assert _stock(world) == [("Tomate", "-1.000", True)]


def test_a_escala_e_a_do_insumo(world: World) -> None:
    """A mesma quantidade entra em kg e é recusada em ml, que não tem casa decimal."""
    leite = _run(
        world,
        "create_ingredient",
        CreateIngredientCommand(world.actor, T1, U1, "Leite", Measure.MILLILITER),
    )
    _receive(world, "0.5")

    with pytest.raises(InvalidQuantityError):
        _receive(world, "0.5", IngredientId(leite.ingredient_id))


@pytest.mark.parametrize(
    ("name", "command"),
    [
        ("record_receipt", lambda a, i: RecordReceiptCommand(a, T1, U1, i, Decimal(1))),
        ("record_loss", lambda a, i: RecordLossCommand(a, T1, U1, i, Decimal(1))),
        ("record_count", lambda a, i: RecordCountCommand(a, T1, U1, i, Decimal(1))),
        ("reverse_entry", lambda a, i: ReverseEntryCommand(a, T1, U1, i, 1)),
        ("list_stock_entries", lambda a, i: ListStockEntriesQuery(a, T1, U1, i, None, 10)),
        ("rename_ingredient", lambda a, i: RenameIngredientCommand(a, T1, i, "Outro")),
        ("delete_ingredient", lambda a, i: DeleteIngredientCommand(a, T1, U1, i)),
    ],
)
def test_insumo_inexistente(
    world: World, name: str, command: Callable[[object, IngredientId], object]
) -> None:
    with pytest.raises(IngredientNotFoundError):
        _run(world, name, command(world.actor, IngredientId("nada")))


def test_o_historico_vem_em_paginas_do_mais_recente(world: World) -> None:
    for _ in range(3):
        _receive(world, "1")

    def pagina(before: int | None, limit: int) -> list[int]:
        query = ListStockEntriesQuery(world.actor, T1, U1, I1, before, limit)
        return [e.number for e in _run(world, "list_stock_entries", query)]

    assert pagina(None, 2) == [3, 2]
    assert pagina(2, 200) == [1]
    assert pagina(1, 1) == []


def test_o_historico_diz_o_nome_de_quem_lancou_numa_leitura_so(world: World) -> None:
    for conta in ("bia", "ze", "ana", "bia"):
        world.actor = world.guard.issue(conta, T1)
        assert _receive(world, "1").recorded_by_name is None
    world.authors.set_name(T1, "ana", "Ana")
    world.authors.set_name(T1, "bia", "Bia")

    pagina = _run(
        world, "list_stock_entries", ListStockEntriesQuery(world.actor, T1, U1, I1, None, 3)
    )

    assert [(e.recorded_by, e.recorded_by_name) for e in pagina] == [
        ("bia", "Bia"),
        ("ana", "Ana"),
        ("ze", None),
    ]
    assert world.authors.asked == [frozenset({"ana", "bia", "ze"})]


@pytest.mark.parametrize(("before", "limit"), [(None, 0), (None, 201), (0, 10), (None, -1)])
def test_recorte_fora_da_faixa_e_recusado(world: World, before: int | None, limit: int) -> None:
    query = ListStockEntriesQuery(world.actor, T1, U1, I1, before, limit)

    with pytest.raises(InvalidStockRequestError):
        _run(world, "list_stock_entries", query)


_ENVIOS: dict[str, type[RecordReceiptCommand] | type[RecordLossCommand]] = {
    "record_receipt": RecordReceiptCommand,
    "record_loss": RecordLossCommand,
}


@pytest.mark.parametrize("name", sorted(_ENVIOS))
def test_repetir_o_envio_devolve_o_mesmo_lancamento(world: World, name: str) -> None:
    command = _ENVIOS[name](world.actor, T1, U1, I1, Decimal("2.5"), "feira", "k1")
    primeiro = _run(world, name, command)
    saldo = _stock(world)
    world.clock.advance(timedelta(minutes=1))

    # `2.500` e `2.5` são a mesma quantidade.
    repetido = _run(world, name, dataclasses.replace(command, quantity=Decimal("2.500")))

    assert repetido == primeiro
    assert _stock(world) == saldo


@pytest.mark.parametrize("name", sorted(_ENVIOS))
def test_a_mesma_chave_com_outro_conteudo_e_recusada(world: World, name: str) -> None:
    command = _ENVIOS[name](world.actor, T1, U1, I1, Decimal("2.5"), "feira", "k1")
    _run(world, name, command)
    saldo = _stock(world)
    (outro,) = set(_ENVIOS) - {name}

    for nome, diferente in (
        (name, dataclasses.replace(command, quantity=Decimal(2))),
        (name, dataclasses.replace(command, note=None)),
        (outro, _ENVIOS[outro](world.actor, T1, U1, I1, Decimal("2.5"), "feira", "k1")),
    ):
        with pytest.raises(EntryRequestReusedError):
            _run(world, nome, diferente)
    assert _stock(world) == saldo
