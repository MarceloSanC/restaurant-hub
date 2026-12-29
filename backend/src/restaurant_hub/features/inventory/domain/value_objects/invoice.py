"""A nota de compra como o estoque a vê: quem vendeu, qual nota e o que veio nela.

Não é a NF-e inteira: imposto, transporte e cobrança não interessam ao estoque. Os tamanhos são
os do leiaute 4.00 (ADR 9.3.0001 §3); aqui eles protegem as colunas e os índices, seja qual for
a origem do valor.
"""

import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Final

from restaurant_hub.features.inventory.domain.exceptions.errors import InvalidInvoiceError

# Chave da NF-e: UF e ano-mês (6 dígitos), CNPJ do emitente (12 alfanuméricos e 2 dígitos),
# modelo, série (3), número (9), forma de emissão, código numérico (8) e dígito verificador.
# O modelo 55 é a NF-e; o cupom do consumidor é o 65.
_ACCESS_KEY: Final = re.compile(r"[0-9]{6}[0-9A-Z]{12}[0-9]{2}55[0-9]{22}")
_TAX_ID: Final = re.compile(r"[0-9A-Z]{12}[0-9]{2}|[0-9]{11}")

MAX_SUPPLIER_NAME_LENGTH: Final = 60
MAX_ITEM_CODE_LENGTH: Final = 60
MAX_ITEM_UNIT_LENGTH: Final = 6
MAX_ITEM_DESCRIPTION_LENGTH: Final = 120
MAX_ITEMS: Final = 990
MAX_ITEM_QUANTITY: Final = Decimal("99999999999.9999")


def _check_text(value: str, field: str, limit: int) -> None:
    if not value.strip():
        raise InvalidInvoiceError(f"{field} vazio")
    if "\x00" in value:
        raise InvalidInvoiceError(f"{field} com o byte NUL")
    if len(value) > limit:
        raise InvalidInvoiceError(f"{field} passa de {limit} caracteres")


@dataclass(frozen=True)
class AccessKey:
    """A chave de acesso de uma NF-e modelo 55: a identidade da nota no país."""

    value: str

    def __post_init__(self) -> None:
        if _ACCESS_KEY.fullmatch(self.value) is None:
            raise InvalidInvoiceError("chave de acesso fora do formato da NF-e modelo 55")

    @property
    def series(self) -> int:
        """A série da nota, como sai impressa."""
        return int(self.value[22:25])

    @property
    def number(self) -> int:
        """O número da nota, como sai impresso."""
        return int(self.value[25:34])


@dataclass(frozen=True)
class Supplier:
    """O emitente da nota.

    Attributes:
        tax_id: CNPJ, ou CPF do produtor rural, sem pontuação.
        name: a razão social ou o nome.
    """

    tax_id: str
    name: str

    def __post_init__(self) -> None:
        if _TAX_ID.fullmatch(self.tax_id) is None:
            raise InvalidInvoiceError("CNPJ ou CPF do fornecedor fora do formato")
        _check_text(self.name, "nome do fornecedor", MAX_SUPPLIER_NAME_LENGTH)


@dataclass(frozen=True)
class SupplierItem:
    """O que identifica um item de fornecedor de uma nota para a outra.

    A unidade faz parte: o mesmo código vendido em caixa e em unidade tem dois fatores.
    """

    supplier_tax_id: str
    code: str
    unit: str

    def __post_init__(self) -> None:
        if _TAX_ID.fullmatch(self.supplier_tax_id) is None:
            raise InvalidInvoiceError("CNPJ ou CPF do fornecedor fora do formato")
        _check_text(self.code, "código do item", MAX_ITEM_CODE_LENGTH)
        _check_text(self.unit, "unidade do item", MAX_ITEM_UNIT_LENGTH)


@dataclass(frozen=True)
class InvoiceItem:
    """Um item da nota.

    Attributes:
        number: a posição na nota, de 1 a 990.
        supplier_item: o que o identifica no fornecedor, com a unidade de venda.
        description: o nome dado pelo fornecedor.
        quantity: quanto veio, na unidade de venda; exato.
        total: o valor bruto do item, em reais.
    """

    number: int
    supplier_item: SupplierItem
    description: str
    quantity: Decimal
    total: Decimal

    def __post_init__(self) -> None:
        if not 1 <= self.number <= MAX_ITEMS:
            raise InvalidInvoiceError(f"número de item fora de 1 a {MAX_ITEMS}")
        _check_text(self.description, "descrição do item", MAX_ITEM_DESCRIPTION_LENGTH)
        # `is_finite` antes de comparar: `NaN < 0` levantaria `InvalidOperation`.
        if not self.quantity.is_finite() or not 0 < self.quantity <= MAX_ITEM_QUANTITY:
            raise InvalidInvoiceError(f"o item {self.number} não tem quantidade válida")


@dataclass(frozen=True)
class PurchaseInvoice:
    """A nota de compra lida.

    Attributes:
        access_key: a chave de acesso.
        supplier: quem vendeu.
        issued_at: quando foi emitida, com fuso.
        items: os itens, na ordem da nota, com números distintos.
    """

    access_key: AccessKey
    supplier: Supplier
    issued_at: datetime
    items: tuple[InvoiceItem, ...]

    def __post_init__(self) -> None:
        if self.issued_at.tzinfo is None:
            raise InvalidInvoiceError("a data de emissão precisa de fuso")
        if not self.items:
            raise InvalidInvoiceError("nota sem itens")
        if len({item.number for item in self.items}) != len(self.items):
            raise InvalidInvoiceError("número de item repetido")
        if any(i.supplier_item.supplier_tax_id != self.supplier.tax_id for i in self.items):
            raise InvalidInvoiceError("item de outro fornecedor")
