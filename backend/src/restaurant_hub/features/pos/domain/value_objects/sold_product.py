"""O que uma linha de venda diz: código no PDV, nome, quantidade e valor.

O produto é nomeado pelo **código do PDV**, nunca por id do `catalog` (ADR 0.0.0034 §2). O limite
e a recusa de espaço nas pontas são os do código em `catalog`: um código que ele nunca guardaria
não casaria com produto nenhum.

Texto é guardado como veio, inclusive o que uma planilha leria como fórmula (`=1+1`, `+ Bacon`):
quem neutraliza é a exportação (ADR 10.1.0002 §4).
"""

import unicodedata
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from restaurant_hub.features.pos.domain.exceptions.errors import InvalidSaleValueError

MAX_PRODUCT_CODE_LENGTH: Final = 60
MAX_PRODUCT_NAME_LENGTH: Final = 120

QUANTITY_PLACES: Final = 3
MONEY_PLACES: Final = 2
_MAX_QUANTITY: Final = Decimal(1_000_000)
_MAX_AMOUNT: Final = Decimal(100_000_000)

# Categorias Unicode que não são texto de uma linha: controle (inclui NUL, tab e quebra de linha)
# e surrogate solto, que não se codifica em UTF-8.
_NOT_TEXT: Final = frozenset({"Cc", "Cs"})


def _check_text(value: str, max_length: int) -> None:
    if not value.strip():
        raise InvalidSaleValueError("não pode ser vazio")
    if any(unicodedata.category(char) in _NOT_TEXT for char in value):
        raise InvalidSaleValueError("tem um caractere que não é texto")
    if value != value.strip():
        raise InvalidSaleValueError("não pode começar nem terminar com espaço")
    if len(value) > max_length:
        raise InvalidSaleValueError(f"passa do limite de {max_length} caracteres")


def _exact(value: Decimal, places: int, limit: Decimal) -> Decimal:
    """O número na escala da coluna; casa a mais é recusada, nunca arredondada."""
    if not value.is_finite():
        raise InvalidSaleValueError("não é um número")
    if value < 0:
        raise InvalidSaleValueError("não pode ser negativo")
    if value >= limit:
        raise InvalidSaleValueError("é alto demais")
    scaled = value.quantize(Decimal(1).scaleb(-places))
    if scaled != value:
        raise InvalidSaleValueError(f"tem mais de {places} casas decimais")
    return scaled


@dataclass(frozen=True)
class ProductCode:
    """O código do produto no PDV, comparado por igualdade exata: `001` não é `1`."""

    value: str

    def __post_init__(self) -> None:
        _check_text(self.value, MAX_PRODUCT_CODE_LENGTH)


@dataclass(frozen=True)
class ProductName:
    """O nome com que o PDV vendeu o produto naquele dia."""

    value: str

    def __post_init__(self) -> None:
        _check_text(self.value, MAX_PRODUCT_NAME_LENGTH)


@dataclass(frozen=True)
class SoldQuantity:
    """Quantidade vendida: maior que zero, com até três casas (venda por peso)."""

    value: Decimal

    def __post_init__(self) -> None:
        scaled = _exact(self.value, QUANTITY_PLACES, _MAX_QUANTITY)
        if not scaled:
            raise InvalidSaleValueError("precisa ser maior que zero")
        object.__setattr__(self, "value", scaled)


@dataclass(frozen=True)
class Money:
    """Valor em reais, exato em centavos; zero é a cortesia."""

    value: Decimal

    def __post_init__(self) -> None:
        object.__setattr__(self, "value", _exact(self.value, MONEY_PLACES, _MAX_AMOUNT))


@dataclass(frozen=True)
class SoldProduct:
    """Um produto vendido num dia.

    Attributes:
        amount: o total cobrado pela quantidade inteira, já com desconto — não o preço unitário.
    """

    code: ProductCode
    name: ProductName
    quantity: SoldQuantity
    amount: Money
