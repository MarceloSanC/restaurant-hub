"""Value object `Phone`: telefone de entregador ou de cliente, como foi digitado."""

import re
from dataclasses import dataclass, field
from typing import Final

from restaurant_hub.features.delivery.domain.exceptions.errors import InvalidPhoneError

# De um fixo sem DDD ao máximo da numeração internacional (E.164).
MIN_PHONE_DIGITS: Final = 8
MAX_PHONE_DIGITS: Final = 15
MAX_PHONE_LENGTH: Final = 30

_ALLOWED: Final = re.compile(r"[0-9+(). -]+")


@dataclass(frozen=True)
class Phone:
    """Telefone, guardado verbatim; `repr` não o mostra (ADR 12.1.0002).

    Raises:
        InvalidPhoneError: outro caractere, ou dígitos de menos ou de mais.
    """

    value: str = field(repr=False)

    def __post_init__(self) -> None:
        if _ALLOWED.fullmatch(self.value) is None or len(self.value) > MAX_PHONE_LENGTH:
            raise InvalidPhoneError("só pode ter dígitos, espaço e os sinais + ( ) . -")
        digits = sum(char.isdigit() for char in self.value)
        if not MIN_PHONE_DIGITS <= digits <= MAX_PHONE_DIGITS:
            raise InvalidPhoneError(
                f"precisa ter de {MIN_PHONE_DIGITS} a {MAX_PHONE_DIGITS} dígitos"
            )
