"""Quanto do insumo vem em uma unidade de venda do fornecedor (caixa → 20 kg)."""

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Final

from restaurant_hub.features.inventory.domain.exceptions.errors import (
    InvalidConversionFactorError,
    InvalidQuantityError,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure, Quantity

# Seis inteiros e seis decimais: com os 15 dígitos da quantidade da nota, o produto tem no
# máximo 27, e o contexto padrão do `decimal` guarda 28. A conta é exata.
MAX_FACTOR: Final = Decimal(999_999)
FACTOR_SCALE: Final = 6


@dataclass(frozen=True)
class ConversionFactor:
    """Fator exato, maior que zero. Casa a mais é recusada, não arredondada."""

    value: Decimal

    def __post_init__(self) -> None:
        # `is_finite` antes de comparar: `NaN < 0` levantaria `InvalidOperation`.
        if not self.value.is_finite():
            raise InvalidConversionFactorError("não é um número")
        if not 0 < self.value <= MAX_FACTOR:
            raise InvalidConversionFactorError(f"precisa ser maior que zero e até {MAX_FACTOR}")
        exact = self.value.quantize(Decimal(1).scaleb(-FACTOR_SCALE))
        if exact != self.value:
            raise InvalidConversionFactorError(f"aceita até {FACTOR_SCALE} casas decimais")
        object.__setattr__(self, "value", exact)

    def convert(self, sold: Decimal, measure: Measure) -> Quantity:
        """A quantidade vendida, na medida do insumo.

        A conta é exata e o resultado é arredondado **uma vez**, no fim, para as casas da
        medida; o meio vai para o par (ADR 9.4.0001 §4).

        Raises:
            InvalidQuantityError: o resultado é zero na medida do insumo, ou passa do máximo.
        """
        exact = sold * self.value
        rounded = exact.quantize(Decimal(1).scaleb(-measure.scale), rounding=ROUND_HALF_EVEN)
        if rounded == 0:
            raise InvalidQuantityError(f"some ao converter para {measure.value}")
        return Quantity(rounded, measure)
