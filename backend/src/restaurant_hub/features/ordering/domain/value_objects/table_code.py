"""Value object `TableCode`: o que o QR code da mesa carrega.

Quem tem o código chega à mesa sem login (Stage 11.4), então ele não pode ser adivinhado nem
derivado do id ou do nome dela. O domínio cobra o piso de tamanho, e o sorteio é do port
`TableCodeGenerator`. Trocar o código invalida o QR code impresso.
"""

import re
from dataclasses import dataclass, field
from typing import Final

from restaurant_hub.features.ordering.domain.exceptions.errors import InvalidTableCodeError

# 22 caracteres de base64url são 128 bits (ADR 11.1.0001 §2).
MIN_TABLE_CODE_LENGTH: Final = 22
MAX_TABLE_CODE_LENGTH: Final = 64

_CODE: Final = re.compile(
    rf"[A-Za-z0-9_-]{{{MIN_TABLE_CODE_LENGTH},{MAX_TABLE_CODE_LENGTH}}}",
)


@dataclass(frozen=True)
class TableCode:
    """Código sorteado da mesa; o `repr` não o mostra, para ele não parar em log."""

    value: str = field(repr=False)

    def __post_init__(self) -> None:
        if _CODE.fullmatch(self.value) is None:
            raise InvalidTableCodeError
