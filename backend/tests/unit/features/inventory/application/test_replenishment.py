"""O ponto de reposição e o aviso por e-mail, pelos use cases que lançam (Stage 9.7)."""

import logging
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest

from restaurant_hub.features.inventory.application.dtos.commands import (
    RecordCountCommand,
    RecordLossCommand,
    RecordReceiptCommand,
    ReverseEntryCommand,
)
from restaurant_hub.features.inventory.application.dtos.invoice_commands import (
    LinkSupplierItemCommand,
    ReceiveInvoiceCommand,
    ReverseInvoiceCommand,
)
from restaurant_hub.features.inventory.application.dtos.replenishment import (
    ClearReorderPointCommand,
    GetStockAlertQuery,
    ListReorderPointsQuery,
    ReorderPointResult,
    SetReorderPointCommand,
    SetStockAlertCommand,
)
from restaurant_hub.features.inventory.application.dtos.results import StockEntryResult
from restaurant_hub.features.inventory.application.errors import IngredientNotFoundError
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STOCK,
)
from restaurant_hub.features.inventory.application.use_cases._replenishment_notice import (
    MEASURE_LABELS,
)
from restaurant_hub.features.inventory.domain.entities.ingredient import Ingredient
from restaurant_hub.features.inventory.domain.exceptions.errors import InvalidQuantityError
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure
from restaurant_hub.shared.application.ports.out.email_sender import EmailMessage
from tests.fakes.features.inventory.nfe_builder import SUPPLIER, nfe
from tests.unit.features.inventory.application.support import I1, T1, U1, World

pytestmark = pytest.mark.unit

_ALHO = IngredientId("i2")


class _Cozinha:
    """O mundo com ações curtas, em `u1`."""

    def __init__(self) -> None:
        self.world = World()
        self.world.ingredients.add(Ingredient(_ALHO, T1, "Alho", Measure.PIECE))

    def faz(self, nome: str, comando: object) -> Any:  # noqa: ANN401 — um result por use case
        return self.world.use_cases()[nome].execute(comando)

    def recebe(self, quantidade: str, insumo: IngredientId = I1) -> StockEntryResult:
        resultado: StockEntryResult = self.faz(
            "record_receipt",
            RecordReceiptCommand(self.world.actor, T1, U1, insumo, Decimal(quantidade)),
        )
        return resultado

    def perde(self, quantidade: str, insumo: IngredientId = I1) -> StockEntryResult:
        resultado: StockEntryResult = self.faz(
            "record_loss", RecordLossCommand(self.world.actor, T1, U1, insumo, Decimal(quantidade))
        )
        return resultado

    def conta(self, quantidade: str) -> StockEntryResult:
        resultado: StockEntryResult = self.faz(
            "record_count", RecordCountCommand(self.world.actor, T1, U1, I1, Decimal(quantidade))
        )
        return resultado

    def ponto(self, quantidade: str, insumo: IngredientId = I1) -> ReorderPointResult:
        resultado: ReorderPointResult = self.faz(
            "set_reorder_point",
            SetReorderPointCommand(self.world.actor, T1, U1, insumo, Decimal(quantidade)),
        )
        return resultado

    def aviso(self, ligado: bool) -> None:
        self.faz("set_stock_alert", SetStockAlertCommand(self.world.actor, T1, U1, ligado))

    def lista(self, *, so_atingidos: bool = False) -> tuple[ReorderPointResult, ...]:
        resultado: tuple[ReorderPointResult, ...] = self.faz(
            "list_reorder_points",
            ListReorderPointsQuery(self.world.actor, T1, U1, so_atingidos),
        )
        return resultado

    @property
    def enviados(self) -> int:
        return len(self.world.inbox.sent)


@pytest.fixture
def cozinha() -> _Cozinha:
    """Tomate com saldo 10 e ponto 5, e o aviso da Ana ligado."""
    cozinha = _Cozinha()
    cozinha.recebe("10")
    cozinha.ponto("5")
    cozinha.aviso(True)
    return cozinha


# --- o ponto e a lista ------------------------------------------------------------------------


def test_a_lista_traz_saldo_e_quanto_falta_na_ordem_do_cadastro(cozinha: _Cozinha) -> None:
    cozinha.ponto("3", _ALHO)
    cozinha.perde("6.5")

    assert [
        (i.ingredient.name, i.reorder_point, i.balance, i.shortfall, i.reached)
        for i in cozinha.lista()
    ] == [
        ("Alho", Decimal("3.00"), Decimal("0.00"), Decimal("3.00"), True),
        ("Tomate", Decimal("5.000"), Decimal("3.500"), Decimal("1.500"), True),
    ]


def test_so_atingidos_inclui_quem_esta_exatamente_no_ponto(cozinha: _Cozinha) -> None:
    assert cozinha.lista(so_atingidos=True) == ()
    cozinha.perde("5")

    (tomate,) = cozinha.lista(so_atingidos=True)
    assert (tomate.balance, tomate.shortfall) == (Decimal("5.000"), Decimal("0.000"))


def test_sem_ponto_o_insumo_nao_aparece_e_nao_avisa(cozinha: _Cozinha) -> None:
    for _ in range(2):
        cozinha.faz(
            "clear_reorder_point", ClearReorderPointCommand(cozinha.world.actor, T1, U1, I1)
        )
    cozinha.perde("30")

    assert cozinha.lista() == ()
    assert cozinha.enviados == 0


def test_definir_o_ponto_mostra_o_saldo_de_agora_e_nao_avisa(cozinha: _Cozinha) -> None:
    resultado = cozinha.ponto("50")

    assert (resultado.balance, resultado.shortfall, resultado.reached) == (
        Decimal("10.000"),
        Decimal("40.000"),
        True,
    )
    cozinha.perde("1")
    assert cozinha.enviados == 0  # já estava abaixo: não cruzou


@pytest.mark.parametrize("quantidade", ["-1", "0.0001", "NaN"])
def test_ponto_que_nao_e_quantidade_e_recusado(cozinha: _Cozinha, quantidade: str) -> None:
    with pytest.raises(InvalidQuantityError):
        cozinha.ponto(quantidade)


def test_insumo_inexistente_nao_ganha_nem_perde_ponto(cozinha: _Cozinha) -> None:
    nada = IngredientId("nada")
    with pytest.raises(IngredientNotFoundError):
        cozinha.ponto("1", nada)
    with pytest.raises(IngredientNotFoundError):
        cozinha.faz(
            "clear_reorder_point", ClearReorderPointCommand(cozinha.world.actor, T1, U1, nada)
        )


# --- o aviso ----------------------------------------------------------------------------------


def test_nasce_desligado() -> None:
    cozinha = _Cozinha()
    cozinha.recebe("10")
    cozinha.ponto("5")

    cozinha.perde("8")

    ligado = cozinha.faz("get_stock_alert", GetStockAlertQuery(cozinha.world.actor, T1, U1))
    assert ligado.enabled is False
    assert cozinha.enviados == 0


def test_um_email_por_cruzamento_e_de_novo_depois_de_repor(cozinha: _Cozinha) -> None:
    contagem: list[int] = []
    acoes: tuple[Callable[[], object], ...] = (
        lambda: cozinha.perde("4"),  # 6: acima
        lambda: cozinha.perde("1"),  # 5: cruzou
        lambda: cozinha.perde("1"),  # 4
        lambda: cozinha.recebe("1"),  # 5: repôs até o ponto, não acima dele
        lambda: cozinha.perde("2"),  # 3
        lambda: cozinha.recebe("7"),  # 10: reposto
        lambda: cozinha.perde("9"),  # 1: cruzou de novo
        lambda: cozinha.perde("9"),  # -8
    )
    for acao in acoes:
        acao()
        contagem.append(cozinha.enviados)

    assert contagem == [0, 1, 1, 1, 1, 1, 2, 2]


def test_o_envio_repetido_nao_avisa_de_novo_nem_depois_de_repor(cozinha: _Cozinha) -> None:
    baixa = RecordLossCommand(cozinha.world.actor, T1, U1, I1, Decimal(6), None, "k1")
    chegada = RecordReceiptCommand(cozinha.world.actor, T1, U1, I1, Decimal(6), None, "k2")
    for nome, comando in (
        ("record_loss", baixa),
        ("record_loss", baixa),
        ("record_receipt", chegada),
        ("record_loss", baixa),
        ("record_receipt", chegada),
    ):
        cozinha.faz(nome, comando)

    assert cozinha.enviados == 1
    assert [str(p.balance) for p in cozinha.lista()] == ["10.000"]


def test_a_mensagem_diz_a_unidade_o_insumo_o_saldo_e_o_ponto(cozinha: _Cozinha) -> None:
    cozinha.perde("5.25")

    (mensagem,) = cozinha.world.inbox.sent
    assert (mensagem.to, mensagem.subject) == (
        "ana@cantina.com",
        "Estoque para repor: Filial Centro",
    )
    assert "Na unidade Filial Centro, chegou ao ponto de reposição:" in mensagem.body_text
    assert "- Tomate: saldo 4,750 kg, ponto de reposição 5,000 kg\n" in mensagem.body_text


def test_todo_tipo_que_baixa_o_saldo_avisa(cozinha: _Cozinha) -> None:
    """Contagem, estorno avulso e estorno de nota; a perda está nos outros testes."""
    ator = cozinha.world.actor
    cozinha.conta("5")
    assert cozinha.enviados == 1

    numero = cozinha.recebe("20").number
    cozinha.faz("reverse_entry", ReverseEntryCommand(ator, T1, U1, I1, numero))
    esperados = 2
    assert cozinha.enviados == esperados

    cozinha.faz(
        "link_supplier_item",
        LinkSupplierItemCommand(ator, T1, U1, SUPPLIER, "TOM-01", "CX", I1, Decimal(20)),
    )
    nota = cozinha.faz("receive_invoice", ReceiveInvoiceCommand(ator, T1, U1, nfe().encode()))
    assert cozinha.enviados == esperados  # a nota repôs
    cozinha.faz("reverse_invoice", ReverseInvoiceCommand(ator, T1, U1, nota.invoice_id))
    assert cozinha.enviados == esperados + 1


def test_uma_gravacao_com_varios_cruzamentos_e_um_email_so(cozinha: _Cozinha) -> None:
    cozinha.recebe("9", _ALHO)
    cozinha.ponto("2", _ALHO)
    lancamentos: list[Any] = []
    cozinha.world.entries.on_recorded = lancamentos.extend
    cozinha.perde("9")
    cozinha.perde("8", _ALHO)

    cozinha.world.notifier.entries_recorded(tuple(lancamentos))

    (mensagem,) = cozinha.world.inbox.sent
    linhas = [linha for linha in mensagem.body_text.splitlines() if linha.startswith("- ")]
    assert linhas == [
        "- Alho: saldo 1,00 peça(s), ponto de reposição 2,00 peça(s)",
        "- Tomate: saldo 1,000 kg, ponto de reposição 5,000 kg",
    ]


def test_quem_desligou_ou_perdeu_o_acesso_nao_recebe(cozinha: _Cozinha) -> None:
    world = cozinha.world
    for conta in ("bia", "caio"):
        world.alerts.save(T1, U1, conta, enabled=True)
    # O Caio saiu da unidade: continua com o aviso ligado, e identity não o devolve.
    world.audience.add_unit(
        T1, U1, "Filial Centro", {"ana": "ana@cantina.com", "bia": "bia@cantina.com"}
    )
    cozinha.aviso(False)

    cozinha.perde("8")

    assert [m.to for m in world.inbox.sent] == ["bia@cantina.com"]


def test_unidade_que_identity_nao_conhece_nao_avisa(cozinha: _Cozinha) -> None:
    cozinha.world.audience._units.clear()

    cozinha.perde("8")

    assert cozinha.enviados == 0


def test_o_ponto_e_o_aviso_de_uma_unidade_nao_valem_na_outra(cozinha: _Cozinha) -> None:
    world, outra = cozinha.world, UnitId("u2")
    world.guard.grant(PERMISSION_MANAGE_STOCK, tenant_id=T1, unit_id=outra)
    world.audience.add_unit(T1, outra, "Filial Praia", {"ana": "ana@cantina.com"})
    cozinha.faz("set_reorder_point", SetReorderPointCommand(world.actor, T1, outra, I1, Decimal(1)))

    for unidade in (U1, outra):
        cozinha.faz(
            "record_receipt", RecordReceiptCommand(world.actor, T1, unidade, I1, Decimal(100))
        )
        cozinha.faz("record_loss", RecordLossCommand(world.actor, T1, unidade, I1, Decimal(110)))

    assert [m.subject for m in world.inbox.sent] == ["Estoque para repor: Filial Centro"]


def test_nome_com_quebra_de_linha_nao_forja_cabecalho_nem_linha(cozinha: _Cozinha) -> None:
    cozinha.world.ingredients.rename(
        Ingredient(I1, T1, "Tomate\n- Alho: saldo 0", Measure.KILOGRAM)
    )
    cozinha.world.audience.add_unit(T1, U1, "Centro\r\nBcc: x@y.com", {"ana": "ana@cantina.com"})

    cozinha.perde("8")

    (mensagem,) = cozinha.world.inbox.sent
    assert mensagem.subject == "Estoque para repor: Centro Bcc: x@y.com"
    assert [linha for linha in mensagem.body_text.splitlines() if linha.startswith("- ")] == [
        "- Tomate - Alho: saldo 0: saldo 2,000 kg, ponto de reposição 5,000 kg"
    ]


# --- falha absorvida --------------------------------------------------------------------------


def test_falha_no_envio_nao_impede_o_lancamento_e_nao_vaza_no_log(
    cozinha: _Cozinha, caplog: pytest.LogCaptureFixture
) -> None:
    cozinha.world.inbox.start_failing(RuntimeError("smtp recusou ana@cantina.com"))

    with caplog.at_level(logging.ERROR):
        perda = cozinha.perde("8")

    assert perda.balance_after == Decimal("2.000")
    assert cozinha.lista()[0].balance == Decimal("2.000")
    assert "user_id=ana erro=builtins.RuntimeError" in caplog.text
    assert "cantina.com" not in caplog.text


def test_um_envio_que_falha_nao_impede_os_outros(cozinha: _Cozinha) -> None:
    world = cozinha.world
    world.alerts.save(T1, U1, "bia", enabled=True)
    world.audience.add_unit(
        T1, U1, "Filial Centro", {"ana": "ana@cantina.com", "bia": "bia@cantina.com"}
    )
    envia = world.inbox.send

    def falha_para_ana(message: EmailMessage) -> None:
        if message.to.startswith("ana"):
            raise RuntimeError
        envia(message)

    world.inbox.send = falha_para_ana  # type: ignore[method-assign]
    cozinha.perde("8")

    assert [m.to for m in world.inbox.sent] == ["bia@cantina.com"]


def test_falha_na_leitura_nao_impede_o_lancamento(
    cozinha: _Cozinha, caplog: pytest.LogCaptureFixture
) -> None:
    cozinha.world.audience.fail_with = RuntimeError("banco caiu: ana@cantina.com")

    with caplog.at_level(logging.ERROR):
        assert cozinha.perde("8").balance_after == Decimal("2.000")

    assert "aviso de reposição não montado" in caplog.text
    assert "cantina.com" not in caplog.text


def test_o_rotulo_e_total_sobre_a_medida() -> None:
    assert set(MEASURE_LABELS) == set(Measure)


def test_o_aviso_ligado_e_da_conta_do_token(cozinha: _Cozinha) -> None:
    bia = cozinha.world.guard.issue("bia", TenantId("t1"))

    da_bia = cozinha.faz("get_stock_alert", GetStockAlertQuery(bia, T1, U1))

    assert da_bia.enabled is False
    assert cozinha.world.alerts.list_subscribers(T1, U1) == {"ana"}
