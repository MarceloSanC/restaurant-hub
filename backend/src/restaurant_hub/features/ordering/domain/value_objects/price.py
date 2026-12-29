"""Value object `Price`: preço em reais, decimal exato com duas casas.

Casa a mais é recusada, não arredondada: arredondar esconderia o erro de quem digitou. Zero vale
(cortesia).
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from restaurant_hub.features.ordering.domain.exceptions.errors import InvalidPriceError

CENT: Final = Decimal("0.01")
MAX_PRICE: Final = Decimal("99999.99")


@dataclass(frozen=True)
class Price:
    """Preço unitário; `amount` sai sempre com duas casas."""

    amount: Decimal

    def __post_init__(self) -> None:
        if not self.amount.is_finite():
            raise InvalidPriceError("não é um número")
        if self.amount < 0:
            raise InvalidPriceError("não pode ser negativo")
        if self.amount > MAX_PRICE:
            raise InvalidPriceError(f"passa do limite de {MAX_PRICE}")
        # `abs` tira o sinal do zero negativo, que é igual a zero mas se escreve "-0.00".
        scaled = abs(self.amount.quantize(CENT))
        if scaled != self.amount:
            raise InvalidPriceError("tem mais de duas casas decimais")
        object.__setattr__(self, "amount", scaled)
