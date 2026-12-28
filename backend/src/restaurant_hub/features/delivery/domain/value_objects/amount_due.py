"""Value object `AmountDue`: o que o entregador cobra na porta, em reais."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from restaurant_hub.features.delivery.domain.exceptions.errors import InvalidAmountDueError

_CENT: Final = Decimal("0.01")
MAX_AMOUNT_DUE: Final = Decimal("99999999.99")


@dataclass(frozen=True)
class AmountDue:
    """Valor exato, com duas casas; zero é "já está pago".

    Casa a mais é recusada, e não arredondada: quem digitou precisa ver o que vai ser cobrado.

    Raises:
        InvalidAmountDueError: não finito, negativo, com casas demais ou acima do teto.
    """

    value: Decimal

    def __post_init__(self) -> None:
        if not self.value.is_finite():
            raise InvalidAmountDueError("precisa ser um número")
        if self.value < 0:
            raise InvalidAmountDueError("não pode ser negativo")
        if self.value > MAX_AMOUNT_DUE:
            raise InvalidAmountDueError(f"passa do limite de {MAX_AMOUNT_DUE}")
        in_cents = self.value.quantize(_CENT)
        if in_cents != self.value:
            raise InvalidAmountDueError("só pode ter duas casas decimais")
        # `abs` tira o sinal de `-0`.
        object.__setattr__(self, "value", abs(in_cents))
