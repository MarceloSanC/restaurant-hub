"""Value object `PosCode`: o código que o PDV usa para o produto.

É a ponte entre a venda e o catálogo (ADR 0.0.0034 §2): `pos` relata o que foi vendido por
este código. Por isso a comparação é **exata** — `"001"` e `"1"` são códigos diferentes, e
`"a1"` não é `"A1"` — e o texto é guardado como veio.

Espaço nas pontas é **recusado**, e não aparado: dois códigos que só diferem nele são iguais
aos olhos de quem digita e diferentes para a venda, e o produto ficaria sem baixa sem que
ninguém visse por quê.
"""

from dataclasses import dataclass
from typing import Final

from restaurant_hub.features.catalog.domain.exceptions.errors import InvalidPosCodeError
from restaurant_hub.features.catalog.domain.value_objects._text import text_defect

MAX_POS_CODE_LENGTH: Final = 60


@dataclass(frozen=True)
class PosCode:
    """Código do produto no PDV, comparado por igualdade exata.

    Raises:
        InvalidPosCodeError: vazio, com NUL, com espaço nas pontas ou longo demais.
    """

    value: str

    def __post_init__(self) -> None:
        defect = text_defect(self.value, MAX_POS_CODE_LENGTH)
        if defect is not None:
            raise InvalidPosCodeError(defect)
        if self.value != self.value.strip():
            raise InvalidPosCodeError("não pode começar nem terminar com espaço")
