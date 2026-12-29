"""Value object `Price`: o preço de um produto no cardápio, em reais.

`Decimal` com duas casas, nunca arredondado: casa a mais é recusada, porque arredondar em
silêncio mudaria o valor que a pessoa digitou. **Zero é preço** (cortesia); quem não tem preço
é `None` no item, não zero.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from restaurant_hub.features.catalog.domain.exceptions.errors import InvalidPriceError

# Teto contra erro de digitação, longe do limite da coluna.
MAX_PRICE: Final = Decimal("99999.99")

_CENT: Final = Decimal("0.01")


@dataclass(frozen=True)
class Price:
    """Preço exato, não negativo, escrito com duas casas.

    Raises:
        InvalidPriceError: não é número, é negativo, passa do teto ou tem fração de centavo.
    """

    amount: Decimal

    def __post_init__(self) -> None:
        # `is_finite` antes de comparar: `NaN < 0` levantaria `InvalidOperation`.
        if not self.amount.is_finite():
            raise InvalidPriceError("não é um número")
        if self.amount < 0:
            raise InvalidPriceError("não pode ser negativo")
        if self.amount > MAX_PRICE:
            raise InvalidPriceError(f"passa do máximo de {MAX_PRICE}")
        # A soma com zero tira o sinal de `-0`.
        exact = self.amount.quantize(_CENT) + 0
        if exact != self.amount:
            raise InvalidPriceError("aceita até 2 casas decimais")
        object.__setattr__(self, "amount", exact)
