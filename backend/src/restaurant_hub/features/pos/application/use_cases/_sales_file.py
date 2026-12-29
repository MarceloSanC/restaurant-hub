"""Leitura do arquivo de venda no modelo do Restaurant Hub (ADR 10.1.0002).

O modelo é nosso, e não o de um PDV: CSV com `;`, uma linha por produto e dia, e as colunas de
`COLUMNS` em qualquer ordem. Um exemplo está em `docs/domain/pos/daily-sales-template.csv`.

É o que o Excel brasileiro grava: vírgula decimal, data `dd/mm/aaaa`, e UTF-8 com BOM ou
Windows-1252 conforme a opção de "Salvar como".

**O arquivo é entrada hostil.** Ele é lido inteiro antes de qualquer gravação, e um defeito recusa
tudo. Coluna que não é do modelo também recusa: é por onde entraria o CPF de um cliente.
"""

import csv
import io
import re
import unicodedata
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Final

from restaurant_hub.features.pos.application.errors import FileProblem, SalesFileRejectedError
from restaurant_hub.features.pos.domain.entities.sales_day import day_defect
from restaurant_hub.features.pos.domain.exceptions.errors import InvalidSaleValueError
from restaurant_hub.features.pos.domain.value_objects.sold_product import (
    MONEY_PLACES,
    QUANTITY_PLACES,
    Money,
    ProductCode,
    ProductName,
    SoldProduct,
    SoldQuantity,
)

DAY: Final = "dia"
CODE: Final = "codigo"
NAME: Final = "nome"
QUANTITY: Final = "quantidade"
AMOUNT: Final = "valor_total"
COLUMNS: Final = (DAY, CODE, NAME, QUANTITY, AMOUNT)

DELIMITER: Final = ";"

# Um mês de uma unidade com 500 produtos vendidos por dia dá 15 mil linhas. O limite de tamanho é
# da borda, que para de receber o arquivo quando ele o passa.
MAX_SALE_LINES: Final = 20_000

# Quantos defeitos a recusa lista; um arquivo no formato errado teria um por linha.
MAX_LISTED_PROBLEMS: Final = 50

_BRAZILIAN_DATE: Final = re.compile(r"([0-9]{2})/([0-9]{2})/([0-9]{4})")
_ISO_DATE: Final = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})")

# O Excel troca um código numérico longo por `7,89123E+12` e perde os dígitos do fim.
_SCIENTIFIC: Final = re.compile(r"[0-9](?:[.,][0-9]+)?E\+[0-9]+", re.IGNORECASE)

# Letra acentuada em UTF-8. Lida como Windows-1252 é um `Ã` seguido de símbolo (`Ã©`), que não
# ocorre em português; `0xA0` fica de fora porque `MAÇÃ` pode vir antes de um espaço fixo.
_UTF8_LETTER: Final = re.compile(rb"\xc3[\x80-\x9f\xa1-\xbf]")


@dataclass(frozen=True)
class SaleRow:
    """Uma linha válida do arquivo."""

    day: date
    product: SoldProduct


class _Problems:
    """Os defeitos encontrados: guarda os primeiros e conta todos."""

    def __init__(self) -> None:
        self._listed: list[FileProblem] = []
        self._count = 0

    def add(self, line: int, column: str | None, reason: str) -> None:
        self._count += 1
        if len(self._listed) < MAX_LISTED_PROBLEMS:
            self._listed.append(FileProblem(line, column, reason))

    def raise_if_any(self) -> None:
        if self._listed:
            raise SalesFileRejectedError(tuple(self._listed), self._count)


def _reject(line: int, reason: str, column: str | None = None) -> SalesFileRejectedError:
    return SalesFileRejectedError((FileProblem(line, column, reason),), 1)


def read_sales_file(content: bytes, imported_at: datetime) -> tuple[SaleRow, ...]:
    """As linhas do arquivo, todas válidas e sem produto repetido no mesmo dia.

    Raises:
        SalesFileRejectedError: qualquer defeito, com a linha e o motivo.
    """
    problems = _Problems()
    lines = _lines(_decode(content), problems)
    header = next(lines, None)
    if header is None:
        problems.raise_if_any()
        raise _reject(1, "o arquivo está vazio")
    positions = _positions(*header)

    rows: list[SaleRow] = []
    first_seen: dict[tuple[date, ProductCode], int] = {}
    for count, (line, cells) in enumerate(lines, start=1):
        if count > MAX_SALE_LINES:
            problems.add(line, None, f"o arquivo passa do limite de {MAX_SALE_LINES} linhas")
            break
        if len(cells) < len(COLUMNS) or any(cells[len(COLUMNS) :]):
            problems.add(line, None, f"precisa ter {len(COLUMNS)} colunas, como o cabeçalho")
            continue
        row = _row(line, {name: cells[at] for name, at in positions.items()}, imported_at, problems)
        if row is None:
            continue
        previous = first_seen.setdefault((row.day, row.product.code), line)
        if previous != line:
            problems.add(line, CODE, f"produto repetido no mesmo dia (já está na linha {previous})")
            continue
        rows.append(row)

    problems.raise_if_any()
    if not rows:
        raise _reject(header[0], "o arquivo não tem nenhuma linha de venda")
    return tuple(rows)


def _decode(content: bytes) -> str:
    """UTF-8 (com ou sem BOM) ou, se não for, Windows-1252.

    O arquivo que mistura as duas é recusado: qualquer das leituras trocaria letras em silêncio.
    """
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        if _UTF8_LETTER.search(content):
            line = content.count(b"\n", 0, error.start) + 1
            raise _reject(
                line, "o texto mistura codificações; salve de novo como CSV UTF-8"
            ) from error
    try:
        return content.decode("cp1252")
    except UnicodeDecodeError as error:
        line = content.count(b"\n", 0, error.start) + 1
        raise _reject(line, "o arquivo não está em UTF-8 nem em Windows-1252") from error


def _lines(text: str, problems: _Problems) -> Iterator[tuple[int, list[str]]]:
    """As linhas com conteúdo, com a posição no arquivo e as células sem espaço em volta.

    A linha em branco é pulada: o Excel grava como `;;;;` a linha que já teve conteúdo. Aspas que
    não fecham encerram a leitura com o defeito anotado, porque dali em diante não há linha certa.
    """
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=DELIMITER, strict=True)
    while True:
        line = reader.line_num + 1
        try:
            raw = next(reader)
        except StopIteration:
            return
        except csv.Error:
            # A mensagem do `csv` é em inglês e fala do analisador, não da planilha.
            problems.add(line, None, "as aspas não fecham ou a célula é longa demais")
            return
        cells = [cell.strip() for cell in raw]
        if any(cells):
            yield line, cells


def _column_name(cell: str) -> str:
    """O nome da coluna sem acento nem caixa, com `_` no lugar do espaço."""
    decomposed = unicodedata.normalize("NFKD", cell)
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return "_".join(plain.casefold().split())


def _positions(line: int, cells: Sequence[str]) -> Mapping[str, int]:
    """Onde está cada coluna do modelo; nem uma a mais, nem uma a menos.

    As vazias no fim não contam: o Excel as grava quando alguma célula ali já foi usada.
    """
    names = [_column_name(cell) for cell in cells]
    while names and not names[-1]:
        names.pop()
    if sorted(names) != sorted(COLUMNS):
        expected = DELIMITER.join(COLUMNS)
        raise _reject(line, f"o cabeçalho precisa ter exatamente as colunas {expected}")
    return {name: names.index(name) for name in COLUMNS}


def _row(
    line: int, cells: Mapping[str, str], imported_at: datetime, problems: _Problems
) -> SaleRow | None:
    """A linha convertida, ou `None` depois de anotar **todos** os defeitos dela."""

    def convert[T](column: str, parse: Callable[[str], T]) -> T | None:
        try:
            return parse(cells[column])
        except InvalidSaleValueError as error:
            problems.add(line, column, error.reason)
            return None

    day = convert(DAY, lambda cell: _parse_day(cell, imported_at))
    code = convert(CODE, _parse_code)
    name = convert(NAME, ProductName)
    quantity = convert(QUANTITY, lambda cell: SoldQuantity(_parse_number(cell, QUANTITY_PLACES)))
    amount = convert(AMOUNT, lambda cell: Money(_parse_number(cell, MONEY_PLACES)))
    if day is None or code is None or name is None or quantity is None or amount is None:
        return None
    return SaleRow(day, SoldProduct(code, name, quantity, amount))


def _parse_day(cell: str, imported_at: datetime) -> date:
    if match := _BRAZILIAN_DATE.fullmatch(cell):
        day, month, year = match.groups()
    elif match := _ISO_DATE.fullmatch(cell):
        year, month, day = match.groups()
    else:
        raise InvalidSaleValueError("escreva a data como 31/12/2026")
    try:
        parsed = date(int(year), int(month), int(day))
    except ValueError as error:
        raise InvalidSaleValueError("a data não existe no calendário") from error
    defect = day_defect(parsed, imported_at)
    if defect is not None:
        raise InvalidSaleValueError(f"a data {defect}")
    return parsed


def _parse_code(cell: str) -> ProductCode:
    if _SCIENTIFIC.fullmatch(cell):
        raise InvalidSaleValueError(
            "o Excel cortou os dígitos do código; formate a coluna como texto e digite de novo"
        )
    return ProductCode(cell)


def _parse_number(cell: str, places: int) -> Decimal:
    """Número com vírgula decimal; o ponto só vale como milhar, e só junto da vírgula.

    `1.234` é recusado porque pode ser mil duzentos e trinta e quatro ou um e pouco.
    """
    pattern = r"-?(?:[0-9]{1,15}|[0-9]{1,3}(?:\.[0-9]{3}){1,4}(?=,))" rf"(?:,[0-9]{{1,{places}}})?"
    if re.fullmatch(pattern, cell) is None:
        raise InvalidSaleValueError(
            f"escreva como 1234,5: vírgula decimal, até {places} casas, sem R$ e sem ponto"
        )
    return Decimal(cell.replace(".", "").replace(",", "."))
