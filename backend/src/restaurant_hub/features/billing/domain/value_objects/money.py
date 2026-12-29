"""Valor em reais, exato."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from restaurant_hub.features.billing.domain.exceptions.errors import InvalidMoneyError

# Teto contra erro de digitação, longe do limite da coluna. Não é regra de preço.
MAX_AMOUNT: Final = Decimal("9999999.99")
_CENT: Final = Decimal("0.01")


@dataclass(frozen=True)
class Money:
    """Quantia positiva em reais, com duas casas. Casa a mais é recusada, não arredondada.

    Attributes:
        amount: o valor, já escrito com duas casas.
    """

    amount: Decimal

    def __post_init__(self) -> None:
        # `is_finite` antes de comparar: `NaN <= 0` levantaria `InvalidOperation`.
        if not self.amount.is_finite():
            raise InvalidMoneyError("não é um número")
        if self.amount <= 0:
            raise InvalidMoneyError("precisa ser maior que zero")
        if self.amount > MAX_AMOUNT:
            raise InvalidMoneyError(f"acima do máximo de {MAX_AMOUNT}")
        exact = self.amount.quantize(_CENT)
        if exact != self.amount:
            raise InvalidMoneyError("use no máximo duas casas decimais")
        object.__setattr__(self, "amount", exact)
