"""A leitura do arquivo: o que o Excel brasileiro grava entra; o defeito sai com linha e motivo."""

import pathlib
from datetime import date
from decimal import Decimal

import pytest

from restaurant_hub.features.pos.application.errors import FileProblem, SalesFileRejectedError
from restaurant_hub.features.pos.application.use_cases._sales_file import (
    MAX_LISTED_PROBLEMS,
    MAX_SALE_LINES,
    SaleRow,
    read_sales_file,
)
from tests.contract.features.pos.support import D1, NOW, sold
from tests.unit.features.pos.application.support import HEADER, sheet

pytestmark = pytest.mark.unit

_TEMPLATE = pathlib.Path(__file__).resolve().parents[5] / "docs/domain/pos/daily-sales-template.csv"
_LINE = "01/12/2026;101;Café;2;13,90"
_ROW = SaleRow(D1, sold("101", "2", "13.90", "Café"))


def _problems(content: bytes) -> list[tuple[int, str | None, str]]:
    with pytest.raises(SalesFileRejectedError) as excinfo:
        read_sales_file(content, NOW)
    assert excinfo.value.problem_count >= len(excinfo.value.problems)
    return [(p.line, p.column, p.reason) for p in excinfo.value.problems]


def _only_problem(content: bytes) -> tuple[int, str | None, str]:
    [problem] = _problems(content)
    return problem


# --- o que entra -------------------------------------------------------------------------------


def test_o_arquivo_modelo_e_aceito() -> None:
    content = _TEMPLATE.read_bytes()
    rows = read_sales_file(content, NOW)

    assert content.startswith(b"\xef\xbb\xbf"), "sem o BOM o Excel troca os acentos"
    assert len(rows) == 8  # noqa: PLR2004
    assert {row.day for row in rows} == {date(2026, 12, 1), date(2026, 12, 2)}
    assert rows[3] == SaleRow(D1, sold("310", "27.845", "2224.82", "Buffet por quilo"))
    assert sum(row.product.amount.value for row in rows) == Decimal("5687.92")


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1252"])
@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_as_codificacoes_do_excel(encoding: str, newline: str) -> None:
    assert read_sales_file(newline.join((HEADER, _LINE)).encode(encoding), NOW) == (_ROW,)


@pytest.mark.parametrize(
    ("header", "line"),
    [
        ("Dia;Código;Nome;Quantidade;Valor total", _LINE),
        (" DIA ; CODIGO;nome;quantidade;VALOR_TOTAL;;", _LINE + ";;"),
        ("valor_total;quantidade;nome;codigo;dia", "13,90;2;Café;101;01/12/2026"),
        (HEADER, "2026-12-01; 101 ;Café;2,000;13,9"),
        (HEADER, '"01/12/2026";"101";"Café";"2";"13,90"'),
        (HEADER, _LINE + ";;"),
    ],
)
def test_as_variacoes_de_escrita(header: str, line: str) -> None:
    assert read_sales_file(sheet(line, header=header), NOW) == (_ROW,)


@pytest.mark.parametrize(
    ("cell", "amount"),
    [("0", "0"), ("1234", "1234"), ("1.234,5", "1234.5"), ("12.345.678,90", "12345678.90")],
)
def test_o_milhar_com_ponto_so_vale_junto_da_virgula(cell: str, amount: str) -> None:
    [row] = read_sales_file(sheet(f"01/12/2026;1;X;1;{cell}"), NOW)
    assert row.product.amount.value == Decimal(amount)


def test_linha_em_branco_nao_conta_e_a_numeracao_e_a_da_planilha() -> None:
    content = sheet("", _LINE, ";;;;", " ; ; ; ; ", "01/12/2026;102;X;0;1")

    assert _only_problem(content) == (6, "quantidade", "precisa ser maior que zero")


def test_aspas_com_quebra_de_linha_nao_desalinham_a_numeracao() -> None:
    content = sheet('01/12/2026;1;"a\nb";1;1', "01/12/2026;2;X;1;x")

    assert [(line, column) for line, column, _ in _problems(content)] == [
        (2, "nome"),
        (4, "valor_total"),
    ]


def test_o_texto_de_formula_entra_como_veio() -> None:
    [row] = read_sales_file(sheet("01/12/2026;=1+1;=HYPERLINK(0);1;1"), NOW)
    assert (row.product.code.value, row.product.name.value) == ("=1+1", "=HYPERLINK(0)")


# --- o que não entra ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("content", "line", "reason"),
    [
        (b"", 1, "vazio"),
        (b"\r\n;;\r\n", 1, "vazio"),
        (sheet(), 1, "nenhuma linha de venda"),
        (_LINE.encode(), 1, "cabeçalho"),
        (sheet(_LINE, header="dia,codigo,nome,quantidade,valor_total"), 1, "cabeçalho"),
        (sheet(_LINE, header="dia;codigo;nome;quantidade"), 1, "cabeçalho"),
        (sheet(_LINE + ";1", header=HEADER + ";cpf"), 1, "cabeçalho"),
        (sheet(_LINE, header=HEADER.replace("nome", "dia")), 1, "cabeçalho"),
        (HEADER.encode("utf-16"), 1, "cabeçalho"),
        (sheet("01/12/2026;1;X;1;1").replace(b"X", b"\x81"), 2, "Windows-1252"),
        (sheet("01/12/2026;1;Café;1;1", "01/12/2026;2;?;1;1").replace(b"?", b"\xe9"), 3, "mistura"),
        (sheet('01/12/2026;1;"X;1;1'), 2, "aspas"),
        (sheet('01/12/2026;1;"X"y;1;1'), 2, "aspas"),
        pytest.param(
            sheet(f"01/12/2026;1;{'x' * 200_000};1;1"), 2, "longa demais", id="celula-gigante"
        ),
        (sheet("01/12/2026;1;X;1"), 2, "5 colunas"),
        (sheet(_LINE + ";123.456.789-00"), 2, "5 colunas"),
    ],
)
def test_o_defeito_do_arquivo_ou_da_linha(content: bytes, line: int, reason: str) -> None:
    found_line, column, found = _only_problem(content)

    assert (found_line, column) == (line, None)
    assert reason in found


@pytest.mark.parametrize(
    ("line", "column", "reason"),
    [
        ("1/12/2026;1;X;1;1", "dia", "31/12/2026"),
        ("01/12/26;1;X;1;1", "dia", "31/12/2026"),
        ("12/31/2026;1;X;1;1", "dia", "não existe"),
        ("31/02/2026;1;X;1;1", "dia", "não existe"),
        ("01/12/0000;1;X;1;1", "dia", "não existe"),
        ("01/12/1999;1;X;1;1", "dia", "anterior a 2000"),
        ("30/12/2026;1;X;1;1", "dia", "futuro"),
        ("\u0660\u0661/12/2026;1;X;1;1", "dia", "31/12/2026"),
        ("01/12/2026;;X;1;1", "codigo", "vazio"),
        ("01/12/2026;7,89123E+12;X;1;1", "codigo", "Excel"),
        ("01/12/2026;7.8e+12;X;1;1", "codigo", "Excel"),
        ("01/12/2026;1\x00;X;1;1", "codigo", "não é texto"),
        ("01/12/2026;1;;1;1", "nome", "vazio"),
        ("01/12/2026;1;X;;1", "quantidade", "vírgula"),
        ("01/12/2026;1;X;0;1", "quantidade", "maior que zero"),
        ("01/12/2026;1;X;-1;1", "quantidade", "negativo"),
        ("01/12/2026;1;X;1,2345;1", "quantidade", "até 3 casas"),
        ("01/12/2026;1;X;1.234;1", "quantidade", "sem ponto"),
        ("01/12/2026;1;X;1;1.50", "valor_total", "sem ponto"),
        ("01/12/2026;1;X;1;12.34,50", "valor_total", "sem ponto"),
        ("01/12/2026;1;X;1;1,500", "valor_total", "até 2 casas"),
        ("01/12/2026;1;X;1;R$ 1,50", "valor_total", "sem R$"),
        ("01/12/2026;1;X;1;1e3", "valor_total", "vírgula"),
        ("01/12/2026;1;X;1;NaN", "valor_total", "vírgula"),
        ("01/12/2026;1;X;1;1_0", "valor_total", "vírgula"),
        ("01/12/2026;1;X;1;\u0663", "valor_total", "vírgula"),
        ("01/12/2026;1;X;1;-1", "valor_total", "negativo"),
        ("01/12/2026;1;X;1;999999999999999", "valor_total", "alto demais"),
        pytest.param(
            "01/12/2026;1;X;1;1" + "0" * 5000, "valor_total", "vírgula", id="numero-gigante"
        ),
    ],
)
def test_o_defeito_da_celula_sai_com_linha_coluna_e_motivo(
    line: str, column: str, reason: str
) -> None:
    found_line, found_column, found = _only_problem(sheet(_LINE, line))

    assert (found_line, found_column) == (3, column)
    assert reason in found


def test_todos_os_defeitos_saem_de_uma_vez() -> None:
    content = sheet("x;;X;1;1", _LINE, "01/12/2026;2;X;x;x")

    assert [(line, column) for line, column, _ in _problems(content)] == [
        (2, "dia"),
        (2, "codigo"),
        (4, "quantidade"),
        (4, "valor_total"),
    ]


def test_o_produto_repetido_no_dia_aponta_a_primeira_linha() -> None:
    content = sheet(_LINE, "02/12/2026;101;Café;2;13,90", "01/12/2026;101;Outro;1;1", _LINE)

    repeated = "produto repetido no mesmo dia (já está na linha 2)"
    assert _problems(content) == [(4, "codigo", repeated), (5, "codigo", repeated)]


def test_a_recusa_nao_repete_o_conteudo_da_celula() -> None:
    """O arquivo errado pode trazer dado do cliente final, e a recusa vai a log e a tela."""
    with pytest.raises(SalesFileRejectedError) as excinfo:
        read_sales_file(sheet("Maria Souza;;;123.456.789-00;x", header=HEADER), NOW)

    assert "Maria" not in str(excinfo.value) + repr(excinfo.value.problems)
    assert "123.456" not in str(excinfo.value) + repr(excinfo.value.problems)


def test_a_lista_de_defeitos_tem_teto_e_a_conta_nao() -> None:
    with pytest.raises(SalesFileRejectedError) as excinfo:
        read_sales_file(sheet(*["01/12/2026;;X;1;1"] * 60), NOW)

    assert len(excinfo.value.problems) == MAX_LISTED_PROBLEMS
    assert excinfo.value.problems[0] == FileProblem(2, "codigo", "não pode ser vazio")
    assert excinfo.value.problem_count == 60  # noqa: PLR2004
    assert str(excinfo.value).endswith("linha 2, coluna codigo: não pode ser vazio")


def test_o_limite_de_linhas() -> None:
    lines = [f"01/12/2026;{n};X;1;1" for n in range(MAX_SALE_LINES)]

    assert len(read_sales_file(sheet(*lines), NOW)) == MAX_SALE_LINES
    line, column, reason = _only_problem(sheet(*lines, "01/12/2026;a mais;X;1;1"))
    assert (line, column) == (MAX_SALE_LINES + 2, None)
    assert str(MAX_SALE_LINES) in reason


def test_maiuscula_com_til_em_windows_1252_nao_parece_mistura() -> None:
    text = f"{HEADER}\r\n01/12/2026;1;MAÇÃ\u00a0E PÃO;1;1\r\n"

    [row] = read_sales_file(text.encode("cp1252"), NOW)

    assert row.product.name.value == "MAÇÃ\u00a0E PÃO"


def test_a_leitura_interrompida_nao_esconde_os_defeitos_de_antes() -> None:
    found = _problems(sheet("01/12/2026;;X;1;1", '01/12/2026;1;"X;1;1'))

    assert [(line, column) for line, column, _ in found] == [(2, "codigo"), (3, None)]


def test_aspas_que_nao_fecham_no_cabecalho() -> None:
    line, column, reason = _only_problem(b'"dia;codigo')

    assert (line, column) == (1, None)
    assert "aspas" in reason
