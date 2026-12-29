"""Baixar, refazer e consultar o dia de venda, sobre os fakes: o aceite da issue #383.

O dia é 27/12 e acaba às 08:00 UTC do dia 28 (05:00 em São Paulo); o relógio começa às 09:00.
"""

from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from restaurant_hub.features.catalog.domain.value_objects.identifiers import (
    ProductId as CatalogProductId,
)
from restaurant_hub.features.catalog.domain.value_objects.identifiers import (
    TenantId as CatalogTenantId,
)
from restaurant_hub.features.catalog.domain.value_objects.pos_code import PosCode
from restaurant_hub.features.inventory.application.dtos.commands import (
    RecipeItemInput,
    RecordCountCommand,
    RecordReceiptCommand,
    SaveRecipeCommand,
)
from restaurant_hub.features.inventory.application.dtos.sales_depletion import (
    DepleteSalesDayCommand,
    GetSalesDepletionQuery,
    IngredientDepletionResult,
    SalesDepletionResult,
)
from restaurant_hub.features.inventory.application.errors import (
    IngredientNotFoundError,
    SalesDayNotImportedError,
    UnitTimezoneUnavailableError,
)
from restaurant_hub.features.inventory.domain.entities.ingredient import Ingredient
from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryKind
from restaurant_hub.features.inventory.domain.exceptions.errors import InvalidQuantityError
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    ProductId,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress
from tests.unit.features.inventory.application.support import DAY, I1, NOW, T1, U1, World

pytestmark = pytest.mark.unit

SAL, OVO = IngredientId("i2"), IngredientId("i3")
HORA = timedelta(hours=1)


@dataclass
class Cozinha:
    """O mundo dos fakes, com o tomate (kg), o sal (g), o ovo (peça) e dois pratos com código."""

    world: World

    def ficha(self, produto: str, **itens: str) -> None:
        """Grava a ficha inteira: `i1="0.25"`."""
        atual = self.world.recipes.find_by_product(T1, ProductId(produto))
        self.world.use_cases()["save_recipe"].execute(
            SaveRecipeCommand(
                self.world.actor,
                T1,
                ProductId(produto),
                tuple(RecipeItemInput(IngredientId(i), Decimal(q)) for i, q in itens.items()),
                atual.version if atual else 0,
            )
        )

    def baixa(self) -> SalesDepletionResult:
        comando = DepleteSalesDayCommand(self.world.actor, T1, U1, DAY)
        feita: SalesDepletionResult = self.world.use_cases()["deplete_sales_day"].execute(comando)
        return feita

    def consulta(self) -> SalesDepletionResult:
        query = GetSalesDepletionQuery(self.world.actor, T1, U1, DAY)
        lida: SalesDepletionResult = self.world.use_cases()["get_sales_depletion"].execute(query)
        return lida

    def recebe(self, insumo: IngredientId, quantidade: str) -> None:
        self.world.use_cases()["record_receipt"].execute(
            RecordReceiptCommand(self.world.actor, T1, U1, insumo, Decimal(quantidade))
        )

    def conta(self, insumo: IngredientId, quantidade: str) -> None:
        self.world.use_cases()["record_count"].execute(
            RecordCountCommand(self.world.actor, T1, U1, insumo, Decimal(quantidade))
        )

    def saldos(self) -> dict[str, str]:
        return {str(i): str(s) for i, s in self.world.entries.list_balances(T1, U1).items()}

    def livro(self, insumo: IngredientId) -> list[tuple[str, str]]:
        """O tipo e a variação de cada lançamento, do primeiro ao último."""
        endereco = StockAddress(T1, U1, insumo)
        entradas = self.world.entries.list_entries(endereco, before=None, limit=100)
        return [(e.kind.value, str(e.delta)) for e in reversed(entradas)]


@pytest.fixture
def cozinha() -> Cozinha:
    world = World()
    world.ingredients.add(Ingredient(SAL, T1, "Sal", Measure.GRAM))
    world.ingredients.add(Ingredient(OVO, T1, "Ovo", Measure.PIECE))
    world.add_product("omelete", "Omelete", code="10")
    world.add_product("salada", "Salada", code="20")
    return Cozinha(world)


def _linhas(resultado: SalesDepletionResult) -> dict[str, tuple[str, str, bool]]:
    def linha(item: IngredientDepletionResult) -> tuple[str, str, bool]:
        return str(item.consumed), str(item.depleted), item.counted

    return {item.ingredient.ingredient_id: linha(item) for item in resultado.ingredients}


def test_baixa_o_vendido_vezes_a_ficha_somado_por_insumo(cozinha: Cozinha) -> None:
    cozinha.ficha("omelete", i3="3", i1="0.05")
    cozinha.ficha("salada", i1="0.2")
    cozinha.recebe(OVO, "100")
    cozinha.world.import_sales(("10", "4"), ("20", "2.5"))

    feita = cozinha.baixa()

    assert _linhas(feita) == {
        OVO: ("12.00", "12.00", False),
        I1: ("0.700", "0.700", False),
    }
    # Sem entrada de tomate, o saldo fica negativo, com o aviso, e a baixa não é recusada.
    assert {i.ingredient.name: (str(i.balance), i.negative) for i in feita.ingredients} == {
        "Ovo": ("88.00", False),
        "Tomate": ("-0.700", True),
    }
    assert (feita.up_to_date, feita.not_depleted) == (True, ())
    assert (feita.depleted_by, feita.depleted_at) == ("ana", NOW)
    entrada = cozinha.world.entries.list_entries(StockAddress(T1, U1, I1), before=None, limit=1)[0]
    assert entrada.kind is EntryKind.SALE
    assert entrada.sales is not None
    assert (entrada.sales.day, entrada.sales.revision) == (DAY, 1)


def test_o_que_nao_baixou_vem_com_o_motivo_e_nao_derruba_o_dia(cozinha: Cozinha) -> None:
    cozinha.ficha("omelete", i3="3")
    cozinha.world.add_product("vazio", "Vazio", code="30")
    cozinha.ficha("vazio", i3="1")
    cozinha.ficha("vazio")
    cozinha.world.import_sales(("10", "1"), ("20", "2"), ("30", "4"), ("99", "0.5"))

    feita = cozinha.baixa()

    assert [
        (i.product_code, i.product_name, str(i.quantity), i.reason, i.product_id)
        for i in feita.not_depleted
    ] == [
        ("20", "Prato 20", "2.000", "no_recipe", "salada"),
        ("30", "Prato 30", "4.000", "no_recipe", "vazio"),
        ("99", "Prato 99", "0.500", "no_product", None),
    ]
    assert cozinha.saldos() == {OVO: "-3.00"}
    assert cozinha.consulta().not_depleted == feita.not_depleted


def test_refazer_sem_mudanca_nao_lanca_nada(cozinha: Cozinha) -> None:
    cozinha.ficha("omelete", i3="3")
    cozinha.world.import_sales(("10", "4"))
    primeira = cozinha.baixa()

    cozinha.world.clock.advance(HORA)
    cozinha.world.import_sales(("10", "4"))  # o mesmo arquivo, enviado de novo
    segunda = cozinha.baixa()

    assert cozinha.livro(OVO) == [("sale", "-12.00")]
    assert segunda == replace(
        primeira, sales_imported_at=NOW + HORA, recipes_as_of=NOW + HORA
    )  # inclusive quem baixou e quando


def test_a_ficha_nova_so_vale_quando_o_dia_e_refeito(cozinha: Cozinha) -> None:
    cozinha.ficha("omelete", i3="3", i2="5")
    cozinha.world.import_sales(("10", "4"))
    cozinha.baixa()

    cozinha.world.clock.advance(HORA)
    cozinha.ficha("omelete", i3="2", i1="0.1")
    assert cozinha.saldos() == {OVO: "-12.00", SAL: "-20"}
    vista = cozinha.consulta()
    assert vista.up_to_date is False
    assert _linhas(vista) == {
        OVO: ("8.00", "12.00", False),
        SAL: ("0", "20", False),  # saiu da ficha
        I1: ("0.400", "0.000", False),  # entrou
    }

    refeita = cozinha.baixa()

    assert refeita.recipes_as_of == refeita.depleted_at == NOW + HORA
    assert refeita.up_to_date
    assert cozinha.livro(OVO) == [("sale", "-12.00"), ("reversal", "12.00"), ("sale", "-8.00")]
    assert cozinha.livro(SAL) == [("sale", "-20"), ("reversal", "20")]
    assert cozinha.livro(I1) == [("sale", "-0.400")]
    assert _linhas(cozinha.consulta()) == {
        OVO: ("8.00", "8.00", False),
        I1: ("0.400", "0.400", False),
    }


def test_o_dia_reimportado_substitui_a_baixa(cozinha: Cozinha) -> None:
    cozinha.ficha("omelete", i3="3")
    cozinha.ficha("salada", i1="0.2")
    cozinha.world.import_sales(("10", "4"), ("20", "1"))
    cozinha.baixa()

    for vendidos, saldo in (("5", "-15.00"), ("2", "-6.00")):
        cozinha.world.import_sales(("10", vendidos), ("20", "1"))
        cozinha.baixa()
        assert cozinha.saldos() == {OVO: saldo, I1: "-0.200"}
    assert len(cozinha.livro(I1)) == 1  # o insumo que não mudou não ganha lançamento

    cozinha.world.import_sales()  # o dia corrigido para "não houve venda"
    vazia = cozinha.baixa()
    assert (vazia.ingredients, vazia.up_to_date) == ((), True)
    assert cozinha.saldos() == {OVO: "0.00", I1: "0.000"}


def test_o_insumo_contado_depois_da_baixa_nao_e_corrigido_de_novo(cozinha: Cozinha) -> None:
    cozinha.ficha("omelete", i3="3", i2="5")
    cozinha.world.import_sales(("10", "4"))
    cozinha.baixa()
    cozinha.world.clock.advance(HORA)
    cozinha.conta(OVO, "50")

    cozinha.world.import_sales(("10", "6"))
    refeita = cozinha.baixa()

    assert _linhas(refeita) == {OVO: ("18.00", "12.00", True), SAL: ("30", "30", False)}
    assert refeita.up_to_date  # refazer de novo não mudaria nada
    assert cozinha.saldos() == {OVO: "50.00", SAL: "-30"}
    antes = cozinha.livro(OVO)
    cozinha.baixa()
    assert cozinha.livro(OVO) == antes


@pytest.mark.parametrize(
    ("contagem", "contado"),
    [
        (datetime(2026, 12, 28, 8, tzinfo=UTC), True),
        (datetime(2026, 12, 28, 7, 59, 59, tzinfo=UTC), False),
        (datetime(2026, 12, 27, 13, tzinfo=UTC), False),
    ],
)
def test_na_primeira_baixa_so_a_contagem_feita_depois_do_dia_encerra_o_insumo(
    cozinha: Cozinha, contagem: datetime, contado: bool
) -> None:
    cozinha.ficha("omelete", i3="3")
    cozinha.world.import_sales(("10", "4"))
    cozinha.world.clock.advance(contagem - NOW)
    cozinha.conta(OVO, "50")
    cozinha.world.clock.advance(timedelta(days=1))

    feita = cozinha.baixa()

    assert _linhas(feita) == {OVO: ("12.00", "0.00" if contado else "12.00", contado)}
    assert cozinha.saldos() == {OVO: "50.00" if contado else "38.00"}
    assert feita.up_to_date


def test_insumo_que_entra_na_ficha_depois_de_contado_nao_e_baixado(cozinha: Cozinha) -> None:
    """Contado entre a primeira baixa e o fim do dia: o instante da primeira baixa é que vale."""
    cozinha.ficha("omelete", i3="3")
    cozinha.world.import_sales(("10", "4"))
    cozinha.world.clock.advance(datetime(2026, 12, 28, 1, tzinfo=UTC) - NOW)
    cozinha.baixa()
    cozinha.world.clock.advance(HORA)
    cozinha.conta(SAL, "500")
    cozinha.conta(OVO, "50")

    for vendidos in ("4", "5", "6"):
        cozinha.world.clock.advance(24 * HORA)
        cozinha.world.import_sales(("10", vendidos))
        cozinha.ficha("omelete", i3="3", i2="5", i1="0.1")
        cozinha.baixa()

    assert cozinha.saldos() == {OVO: "50.00", SAL: "500", I1: "-0.600"}


def test_com_o_dia_aberto_baixar_contar_e_refazer_nao_desconta_a_venda_duas_vezes(
    cozinha: Cozinha,
) -> None:
    """Issue #440. Às 15h saíram 4 omeletes; às 16h, com 6 vendidas, conta-se; no fim foram 10."""
    cozinha.ficha("omelete", i3="3", i2="5")
    cozinha.world.clock.advance(datetime(2026, 12, 27, 18, tzinfo=UTC) - NOW)
    cozinha.recebe(OVO, "100")
    cozinha.recebe(SAL, "1000")
    cozinha.world.import_sales(("10", "4"))
    cozinha.baixa()
    assert cozinha.saldos() == {OVO: "88.00", SAL: "980"}
    cozinha.world.clock.advance(HORA)
    cozinha.conta(OVO, "82")

    cozinha.world.clock.advance(24 * HORA)
    cozinha.world.import_sales(("10", "10"), ("20", "5"))
    cozinha.ficha("salada", i3="1")
    refeita = cozinha.baixa()

    # O ovo fica como a contagem deixou, e a linha diz que o resto da venda não saiu dele.
    assert _linhas(refeita) == {OVO: ("35.00", "12.00", True), SAL: ("50", "50", False)}
    assert cozinha.saldos() == {OVO: "82.00", SAL: "950"}
    livro = cozinha.livro(OVO)
    assert cozinha.baixa().up_to_date
    assert cozinha.livro(OVO) == livro


def test_a_contagem_de_antes_da_baixa_nao_impede_refazer(cozinha: Cozinha) -> None:
    cozinha.world.clock.advance(-2 * HORA)
    cozinha.conta(OVO, "50")
    cozinha.world.clock.advance(2 * HORA)
    cozinha.ficha("omelete", i3="3")
    cozinha.world.import_sales(("10", "4"))
    cozinha.baixa()

    cozinha.world.import_sales(("10", "5"))
    cozinha.baixa()

    assert cozinha.saldos() == {OVO: "35.00"}


def test_a_fracao_so_e_arredondada_no_total_do_insumo(cozinha: Cozinha) -> None:
    cozinha.ficha("omelete", i1="0.001", i2="3", i3="0.01")
    cozinha.ficha("salada", i1="0.001", i2="2", i3="0.01")
    cozinha.world.import_sales(("10", "0.5"), ("20", "0.5"))

    feita = cozinha.baixa()

    # Por produto seriam 0.000 + 0.000 kg, 2 + 1 g e 0.00 + 0.00 peça.
    assert _linhas(feita) == {
        I1: ("0.001", "0.001", False),
        SAL: ("2", "2", False),  # 2,5 g: o meio vai para o par
        OVO: ("0.01", "0.01", False),
    }


def test_o_consumo_que_some_na_escala_nao_vira_lancamento(cozinha: Cozinha) -> None:
    cozinha.ficha("omelete", i2="1")
    cozinha.world.import_sales(("10", "0.5"))

    feita = cozinha.baixa()

    assert (feita.ingredients, feita.not_depleted, feita.up_to_date) == ((), (), True)
    assert cozinha.saldos() == {}


def test_o_consumo_absurdo_e_recusado_com_o_nome_do_insumo(cozinha: Cozinha) -> None:
    cozinha.ficha("omelete", i2="99999999")
    cozinha.world.import_sales(("10", "1.001"))

    with pytest.raises(InvalidQuantityError, match="Sal"):
        cozinha.baixa()
    assert cozinha.saldos() == {}


def test_o_produto_desativado_baixa_e_o_codigo_e_o_de_agora(cozinha: Cozinha) -> None:
    cozinha.world.add_product("antigo", "Fora de linha", active=False, code="30")
    cozinha.ficha("antigo", i3="1")
    cozinha.ficha("salada", i3="7")
    cozinha.world.import_sales(("30", "2"))
    cozinha.baixa()
    assert cozinha.saldos() == {OVO: "-2.00"}

    # O código passa do desativado para a salada, e refazer o dia segue o dono novo.
    produtos = {
        p.id: p
        for p in cozinha.world.catalog.list_by_tenant(
            CatalogTenantId(T1), include_inactive=True, limit=None, offset=0
        )
    }
    antigo, salada = produtos[CatalogProductId("antigo")], produtos[CatalogProductId("salada")]
    cozinha.world.catalog.update(replace(antigo, pos_code=None, version=antigo.version + 1))
    cozinha.world.catalog.update(
        replace(salada, pos_code=PosCode("30"), version=salada.version + 1)
    )
    cozinha.baixa()
    assert cozinha.saldos() == {OVO: "-14.00"}


def test_sem_venda_importada_ou_sem_fuso_nao_ha_o_que_baixar(cozinha: Cozinha) -> None:
    for acao in (cozinha.baixa, cozinha.consulta):
        with pytest.raises(SalesDayNotImportedError, match="2026-12-27"):
            acao()

    cozinha.world.import_sales(("10", "1"))
    cozinha.world.timezones.zones.clear()
    for acao in (cozinha.baixa, cozinha.consulta):
        with pytest.raises(UnitTimezoneUnavailableError):
            acao()
    assert cozinha.world.depletions.days == {}


def test_o_insumo_que_some_durante_a_leitura_recusa_o_dia(cozinha: Cozinha) -> None:
    cozinha.ficha("omelete", i3="3")
    cozinha.world.import_sales(("10", "1"))
    del cozinha.world.ingredients._ingredients[OVO]

    with pytest.raises(IngredientNotFoundError):
        cozinha.baixa()


def test_a_consulta_antes_da_primeira_baixa_e_a_previa(cozinha: Cozinha) -> None:
    cozinha.ficha("omelete", i3="3")
    cozinha.world.import_sales(("10", "4"))

    previa = cozinha.consulta()

    assert _linhas(previa) == {OVO: ("12.00", "0.00", False)}
    assert (previa.depleted_by, previa.depleted_at, previa.up_to_date) == (None, None, False)
    assert cozinha.saldos() == {}
    assert cozinha.world.depletions.days == {}
    # Ninguém baixou: não há nome a procurar.
    assert (previa.depleted_by_name, cozinha.world.authors.asked) == (None, [])


def test_a_consulta_diz_o_nome_de_quem_baixou_e_a_escrita_nao(cozinha: Cozinha) -> None:
    """ADR 0.0.0039 §5 e §6: lido na consulta, e nulo na conta sem nome."""
    cozinha.ficha("omelete", i3="3")
    cozinha.world.import_sales(("10", "4"))

    feita = cozinha.baixa()
    sem_nome = cozinha.consulta()
    cozinha.world.authors.set_name(T1, "ana", "Ana")
    com_nome = cozinha.consulta()

    assert [(d.depleted_by, d.depleted_by_name) for d in (feita, sem_nome, com_nome)] == [
        ("ana", None),
        ("ana", None),
        ("ana", "Ana"),
    ]
    assert cozinha.world.authors.asked == [frozenset({"ana"})] * 2
