"""Unidade de medida do insumo e a quantidade exata nela.

Cada unidade de medida tem uma **escala**: quantas casas decimais uma quantidade nela pode
ter. A quantidade é `Decimal` e nunca é arredondada: casa a mais é recusada, porque
arredondar em silêncio faria o saldo divergir do que a pessoa digitou (ADR 9.2.0001 §3). Quem
converte o item de uma nota arredonda antes de chegar aqui (`conversion_factor.py`).
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Final

from restaurant_hub.features.inventory.domain.exceptions.errors import InvalidQuantityError

# A maior quantidade de um lançamento. Erro de digitação, não regra de negócio: longe do que
# um restaurante movimenta e longe do limite da coluna, para que nenhuma soma a estoure.
MAX_QUANTITY: Final = Decimal(99_999_999)


class Measure(StrEnum):
    """Conjunto fechado das unidades de medida de insumo."""

    KILOGRAM = "kg"
    GRAM = "g"
    LITER = "l"
    MILLILITER = "ml"
    PIECE = "piece"

    @property
    def scale(self) -> int:
        """Quantas casas decimais uma quantidade nesta unidade pode ter."""
        return _SCALES[self]

    def at_scale(self, amount: Decimal) -> Decimal:
        """O mesmo valor escrito com as casas desta unidade (`5` kg → `5.000`).

        A soma com zero tira o sinal de `-0`, que apareceria como saldo "-0.000".
        """
        return amount.quantize(Decimal(1).scaleb(-self.scale)) + 0


# Total sobre `Measure`, com teste. Alargar uma escala é seguro (a coluna guarda três casas);
# estreitar invalida o que já foi lançado.
_SCALES: Final[dict[Measure, int]] = {
    Measure.KILOGRAM: 3,
    Measure.GRAM: 0,
    Measure.LITER: 3,
    Measure.MILLILITER: 0,
    Measure.PIECE: 2,
}


@dataclass(frozen=True)
class Quantity:
    """Quantidade de insumo, exata e não negativa, na escala da unidade de medida.

    Attributes:
        amount: o valor, já escrito na escala de `measure`.
        measure: a unidade de medida do insumo.
    """

    amount: Decimal
    measure: Measure

    def __post_init__(self) -> None:
        # `is_finite` antes de comparar: `NaN < 0` levantaria `InvalidOperation`.
        if not self.amount.is_finite():
            raise InvalidQuantityError("não é um número")
        if self.amount < 0:
            raise InvalidQuantityError("não pode ser negativa")
        if self.amount > MAX_QUANTITY:
            raise InvalidQuantityError(f"acima do máximo de {MAX_QUANTITY}")
        exact = self.measure.at_scale(self.amount)
        if exact != self.amount:
            raise InvalidQuantityError(
                f"{self.measure.value} aceita até {self.measure.scale} casa(s) decimal(is)"
            )
        object.__setattr__(self, "amount", exact)
